import fs from 'node:fs';
import path from 'node:path';
import { inspectPng } from './inspect-png.mjs';

const defaults = ['.impeccable/review/desktop.png', '.impeccable/review/mobile.png'];
const maxFileBytes = 32 * 1024 * 1024;

function inside(root, file) {
  const relative = path.relative(root, file);
  return relative !== '..' && !relative.startsWith(`..${path.sep}`) && !path.isAbsolute(relative);
}

// Capture tools may still be replacing a file. Bound the read to the measured
// size and reject a different file or a change during the read.
function readCapture(file, info) {
  const { O_RDONLY, O_NOFOLLOW, O_NONBLOCK } = fs.constants;
  const fd = fs.openSync(file, O_RDONLY | O_NOFOLLOW | O_NONBLOCK);
  try {
    const current = fs.fstatSync(fd, { bigint: true });
    if (!current.isFile() || current.dev !== info.dev || current.ino !== info.ino || current.size !== info.size) {
      throw new Error('Capture changed before reading.');
    }
    const bytes = Buffer.alloc(Number(current.size));
    let offset = 0;
    while (offset < bytes.length) {
      const count = fs.readSync(fd, bytes, offset, bytes.length - offset, offset);
      if (!count) throw new Error('Capture changed while reading.');
      offset += count;
    }
    const after = fs.fstatSync(fd, { bigint: true });
    if (after.size !== current.size || after.mtimeNs !== current.mtimeNs) throw new Error('Capture changed while reading.');
    return bytes;
  } finally {
    fs.closeSync(fd);
  }
}

function inspectCapture(root, name, seen) {
  const result = { path: name };
  try {
    const file = path.resolve(root, name);
    if (!inside(root, file)) throw new Error('Capture path leaves the selected app.');
    const resolved = fs.realpathSync(file);
    if (!inside(root, resolved)) throw new Error('Capture link leaves the selected app.');
    const info = fs.statSync(resolved, { bigint: true });
    if (!info.isFile()) throw new Error('Expected a regular file.');
    const identity = `${info.dev}:${info.ino}`;
    if (seen.has(identity)) throw new Error('Provide a distinct file for each required capture.');
    seen.add(identity);
    if (info.size > maxFileBytes) throw new Error('Capture exceeds the 32 MiB file limit.');
    return { ...result, ...inspectPng(readCapture(resolved, info)) };
  } catch (error) {
    if (error.code === 'ENOENT') return { ...result, status: 'recapture', reason: 'Missing capture.' };
    return { ...result, status: 'unverified', reason: error.code || error.message };
  }
}

// The caller has already resolved the app. No context lookup, hook or project writes.
export function checkCaptures(root, names = defaults) {
  if (names.length < 2 || names.length > 32 || names.some(name => !name.trim() || name === '-')) {
    throw new Error('Pass desktop and mobile paths first, with up to 32 captures in total.');
  }
  const seen = new Set();
  const captures = names.map(name => inspectCapture(root, name, seen));
  const status = captures.some(item => item.status === 'unverified') ? 'unverified'
    : captures.some(item => item.status === 'recapture') ? 'recapture' : 'ready-for-review';
  return { status, captures };
}
