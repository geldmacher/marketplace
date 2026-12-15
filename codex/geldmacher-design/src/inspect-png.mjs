import zlib from 'node:zlib';

const signature = Buffer.from('89504e470d0a1a0a', 'hex');
const maxDecodedBytes = 128 * 1024 * 1024;
const channels = [1, 0, 3, 1, 2, 0, 4];
const depths = [[1, 2, 4, 8, 16], [], [8, 16], [1, 2, 4, 8], [8, 16], [], [8, 16]];
// Each pass gives the first column and row, then the horizontal and vertical steps.
const adam7 = [
  [0, 0, 8, 8], [4, 0, 8, 8], [0, 4, 4, 8], [2, 0, 4, 4],
  [0, 2, 2, 4], [1, 0, 2, 2], [0, 1, 1, 2],
];

// Node 22.0 and 22.1 predate zlib.crc32.
const crc32 = zlib.crc32 ?? (bytes => {
  let crc = 0xffffffff;
  for (const byte of bytes) {
    crc ^= byte;
    for (let bit = 0; bit < 8; bit++) crc = (crc >>> 1) ^ ((crc & 1) ? 0xedb88320 : 0);
  }
  return (crc ^ 0xffffffff) >>> 0;
});

function invalid(reason) {
  return { status: 'recapture', reason };
}

function paeth(left, above, diagonal) {
  const estimate = left + above - diagonal;
  const a = Math.abs(estimate - left);
  const b = Math.abs(estimate - above);
  const c = Math.abs(estimate - diagonal);
  if (a <= b && a <= c) return left;
  return b <= c ? above : diagonal;
}

// Indexed PNG filters operate on packed bytes. Reconstruct in place so the
// next row sees every bit, including padding that does not represent a pixel.
function validPaletteRow(raw, offset, stride, firstRow, columns, depth, entries) {
  const filter = raw[offset];
  const mask = (1 << depth) - 1;
  let left = 0, diagonal = 0;
  let remaining = columns;
  for (let pos = offset + 1; pos < offset + stride; pos++) {
    const above = firstRow ? 0 : raw[pos - stride];
    let value = raw[pos];
    switch (filter) {
      case 1: value += left; break;
      case 2: value += above; break;
      case 3: value += (left + above) >>> 1; break;
      case 4: value += paeth(left, above, diagonal); break;
    }
    value &= 255;
    raw[pos] = value;
    left = value;
    diagonal = above;
    for (let shift = 8 - depth; shift >= 0 && remaining > 0; shift -= depth, remaining--) {
      if (((value >>> shift) & mask) >= entries) return false;
    }
  }
  return true;
}

function checkRows(header, data, paletteEntries) {
  const width = header.readUInt32BE(0);
  const height = header.readUInt32BE(4);
  const bits = header[8] * channels[header[9]];
  // A full palette covers every possible index at this bit depth.
  const checkPalette = header[9] === 3 && paletteEntries < 2 ** bits;
  const passes = header[12] ? adam7 : [[0, 0, 1, 1]];
  let expected = 0;
  const rows = [];
  for (const [x, y, dx, dy] of passes) {
    if (width <= x || height <= y) continue;
    const columns = Math.ceil((width - x) / dx);
    const stride = 1 + Math.ceil(columns * bits / 8);
    const count = Math.ceil((height - y) / dy);
    expected += stride * count;
    rows.push({ stride, count, columns });
  }
  if (expected > maxDecodedBytes) throw new Error('Capture exceeds the 128 MiB decoded limit.');

  let raw;
  try {
    raw = zlib.inflateSync(Buffer.concat(data), { maxOutputLength: expected });
  } catch (error) {
    if (!['Z_DATA_ERROR', 'Z_BUF_ERROR', 'Z_NEED_DICT', 'ERR_BUFFER_TOO_LARGE'].includes(error.code)) throw error;
    return invalid('Corrupt or oversized PNG image data.');
  }
  if (raw.length !== expected) return invalid('Incomplete PNG image data.');
  let offset = 0;
  for (const { stride, count, columns } of rows) {
    for (let i = 0; i < count; i++, offset += stride) {
      if (raw[offset] > 4) return invalid('Invalid PNG scanline filter.');
      if (checkPalette && !validPaletteRow(raw, offset, stride, i === 0, columns, bits, paletteEntries)) {
        return invalid('PNG palette index out of range.');
      }
    }
  }
  return { status: 'valid', width, height };
}

// Verify the critical structure and compressed rows of a still PNG. Visual
// completeness and correspondence to the intended viewport require review.
export function inspectPng(bytes) {
  if (!bytes.subarray(0, 8).equals(signature)) return invalid('Expected a PNG signature.');
  let header;
  let paletteEntries = 0;
  let dataEnded = false;
  let chunks = 0;
  const data = [];
  for (let offset = 8; offset < bytes.length;) {
    if (++chunks > 65536) throw new Error('PNG chunk limit exceeded.');
    if (bytes.length - offset < 12) return invalid('Truncated PNG chunk.');
    const length = bytes.readUInt32BE(offset);
    const end = offset + 8 + length;
    if (end + 4 > bytes.length) return invalid('Truncated PNG chunk data.');
    const type = bytes.toString('latin1', offset + 4, offset + 8);
    if (!/^[A-Za-z]{2}[A-Z][A-Za-z]$/.test(type)) return invalid('Invalid PNG chunk type.');
    if (crc32(bytes.subarray(offset + 4, end)) !== bytes.readUInt32BE(end)) {
      return invalid(`Invalid ${type} checksum.`);
    }
    const body = bytes.subarray(offset + 8, end);
    offset = end + 4;
    if (!header && type !== 'IHDR') return invalid('Missing PNG header.');
    if (data.length && type !== 'IDAT') dataEnded = true;

    if (type === 'IHDR') {
      if (header || length !== 13) return invalid('Invalid PNG header.');
      header = body;
      const width = body.readUInt32BE(0), height = body.readUInt32BE(4);
      if (!width || !height || width > 0x7fffffff || height > 0x7fffffff) return invalid('Invalid PNG dimensions.');
      if (!depths[body[9]]?.includes(body[8]) || body[10] || body[11] || body[12] > 1) {
        return invalid('Invalid PNG color depth, compression, filter or interlace method.');
      }
    } else if (type === 'PLTE') {
      const entries = length / 3;
      if (paletteEntries || data.length || !Number.isInteger(entries) || entries < 1 || entries > 256
          || [0, 4].includes(header[9]) || (header[9] === 3 && entries > 2 ** header[8])) {
        return invalid('Invalid PNG palette.');
      }
      paletteEntries = entries;
    } else if (type === 'IDAT') {
      if (header[9] === 3 && !paletteEntries) return invalid('Missing PNG palette.');
      if (dataEnded) return invalid('Nonconsecutive PNG image data.');
      data.push(body);
    } else if (type === 'IEND') {
      if (length || !data.length || offset !== bytes.length) return invalid('Invalid PNG ending or missing image data.');
      return checkRows(header, data, paletteEntries);
    } else if (type === 'acTL' || type[0] === type[0].toUpperCase()) {
      throw new Error(`Unsupported screenshot chunk: ${type}.`);
    }
  }
  return invalid('Missing PNG end chunk.');
}
