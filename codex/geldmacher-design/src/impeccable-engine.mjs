import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { createHash, randomBytes } from 'node:crypto';
import { spawn, spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

export const enginePlatforms = Object.freeze(['darwin-arm64', 'darwin-x64', 'linux-arm64', 'linux-x64', 'windows-x64']);
export const DEFAULT_DOWNLOAD_TIMEOUT_MS = 60_000;
const MAX_REDIRECTS = 5;
const REDIRECT_STATUSES = new Set([301, 302, 303, 307, 308]);
const CONCURRENT_RENAME_ERRORS = new Set(['EPERM', 'EACCES', 'EBUSY', 'EEXIST']);
const CACHE_LOCK_FILENAME = '.download.lock';
const CACHE_ERROR_FILENAME = '.download.error';
const LOCK_STARTUP_GRACE_MS = 5_000;
const LOCK_STALE_GRACE_MS = 30_000;

export const engineFile = (platform) => `impeccable-${platform}${platform === 'windows-x64' ? '.exe' : ''}`;
export const engineBinaryName = (platform) => (platform === 'windows-x64' ? 'impeccable.exe' : 'impeccable');
export const enginePlatformKey = (platform = process.platform, arch = process.arch) => {
  const os = platform === 'win32' ? 'windows' : platform;
  // Upstream #2348: no windows-arm64 engine ships. Windows on ARM runs the verified x64 binary.
  if (os === 'windows' && (arch === 'arm64' || arch === 'arm')) return 'windows-x64';
  return `${os}-${arch}`;
};
export const engineCacheRelativePath = (tag, platform) => `${tag}/${platform}/${engineBinaryName(platform)}`;

function taggedError(message) {
  return Object.assign(new Error(message), { isImpeccableEngineError: true });
}

function formatCacheFsError(error, { tag, platformKey, targetPath, cacheRoot, action = 'write' }) {
  if (error?.isImpeccableEngineError) return error;
  return taggedError(
    `Cannot ${action} Impeccable engine ${tag} (${platformKey}) at cache path ${targetPath}: ${error?.message || String(error)}. Ensure ${cacheRoot} is writable or set GELDMACHER_DESIGN_ENGINE_CACHE_DIR to a writable absolute directory.`,
  );
}

export function validateEngine(engine) {
  const exact = (value, keys) => value && typeof value === 'object' && JSON.stringify(Object.keys(value).sort()) === JSON.stringify([...keys].sort());
  if (!exact(engine, ['version', 'tag', 'tagObject', 'commit', 'releaseId', 'assets'])
    || !/^\d+\.\d+\.\d+$/.test(engine.version) || engine.tag !== `engine-v${engine.version}`
    || !/^[a-f0-9]{40}$/.test(engine.tagObject) || !/^[a-f0-9]{40}$/.test(engine.commit)
    || !Number.isSafeInteger(engine.releaseId) || engine.releaseId <= 0
    || !exact(engine.assets, enginePlatforms)) throw new Error('Invalid engine release provenance or platform matrix.');
  for (const platform of enginePlatforms) {
    const asset = engine.assets[platform];
    if (!exact(asset, ['id', 'url', 'sha256', 'size']) || !Number.isSafeInteger(asset.id) || asset.id <= 0
      || asset.url !== `https://github.com/pbakaus/impeccable/releases/download/${engine.tag}/${engineFile(platform)}`
      || !/^[a-f0-9]{64}$/.test(asset.sha256) || !Number.isSafeInteger(asset.size) || asset.size <= 0) {
      throw new Error(`Invalid engine asset provenance: ${platform}`);
    }
  }
  return engine;
}

export function physicalFile(root, relative) {
  if (!fs.lstatSync(root).isDirectory()) throw new Error('Plugin root must be a physical directory.');
  const base = fs.realpathSync(root);
  let current = base;
  if (path.isAbsolute(relative) || relative.split(/[\\/]/).includes('..')) throw new Error('Engine path escapes plugin root.');
  for (const segment of relative.split('/')) {
    current = path.join(current, segment);
    if (fs.lstatSync(current).isSymbolicLink()) throw new Error(`Plugin path crosses a symlink: ${relative}`);
  }
  if (!fs.lstatSync(current).isFile()) throw new Error(`Plugin path is not a regular file: ${relative}`);
  return current;
}

export function readEnginePin(root) {
  const relative = fs.existsSync(path.join(root, 'upstream/impeccable.pin.json'))
    ? 'upstream/impeccable.pin.json' : 'licenses/impeccable-pin.json';
  const pin = JSON.parse(fs.readFileSync(physicalFile(root, relative), 'utf8'));
  if (pin.schemaVersion !== 2) throw new Error('Native engine requires Impeccable pin schema 2.');
  validateEngine(pin.engine);
  return pin;
}

function isAbsolutePath(value, pathApi) {
  return typeof value === 'string' && value.length > 0 && !value.includes('\0') && pathApi.isAbsolute(value);
}

export function resolveEngineCacheRoot({ env = process.env, platform = process.platform, homeDir } = {}) {
  const pathApi = platform === 'win32' ? path.win32 : path.posix;
  const override = env.GELDMACHER_DESIGN_ENGINE_CACHE_DIR;
  if (override !== undefined && override !== '') {
    if (!isAbsolutePath(override, pathApi)) {
      throw new Error('GELDMACHER_DESIGN_ENGINE_CACHE_DIR must be an absolute path.');
    }
    return pathApi.normalize(override);
  }
  const xdg = isAbsolutePath(env.XDG_CACHE_HOME, pathApi) ? env.XDG_CACHE_HOME : null;
  if (platform === 'win32') {
    if (isAbsolutePath(env.LOCALAPPDATA, pathApi)) {
      return pathApi.join(env.LOCALAPPDATA, 'geldmacher-design', 'Cache', 'impeccable-engine');
    }
    if (xdg) return pathApi.join(xdg, 'geldmacher-design', 'impeccable-engine');
    const winHome = homeDir
      || env.USERPROFILE
      || (env.HOMEDRIVE && env.HOMEPATH ? `${env.HOMEDRIVE}${env.HOMEPATH}` : '')
      || (process.platform === 'win32' ? os.homedir() : '');
    if (!isAbsolutePath(winHome, pathApi)) {
      throw new Error('Unable to determine Impeccable engine cache directory. Set GELDMACHER_DESIGN_ENGINE_CACHE_DIR to an absolute path.');
    }
    return pathApi.join(winHome, 'AppData', 'Local', 'geldmacher-design', 'Cache', 'impeccable-engine');
  }
  if (xdg) return pathApi.join(xdg, 'geldmacher-design', 'impeccable-engine');
  const home = homeDir || env.HOME || os.homedir();
  if (!isAbsolutePath(home, pathApi)) {
    throw new Error('Unable to determine Impeccable engine cache directory. Set GELDMACHER_DESIGN_ENGINE_CACHE_DIR to an absolute path.');
  }
  if (platform === 'darwin') {
    return pathApi.join(home, 'Library', 'Caches', 'geldmacher-design', 'impeccable-engine');
  }
  return pathApi.join(home, '.cache', 'geldmacher-design', 'impeccable-engine');
}

function lstatOrNull(target) {
  try {
    return fs.lstatSync(target);
  } catch (error) {
    if (error?.code === 'ENOENT') return null;
    throw error;
  }
}

function assertPhysicalDirectory(dirPath, label, context) {
  let stat;
  try {
    stat = lstatOrNull(dirPath);
  } catch (error) {
    throw formatCacheFsError(error, { ...context, targetPath: dirPath, action: 'access' });
  }
  if (!stat) return null;
  if (stat.isSymbolicLink()) throw taggedError(`Impeccable engine cache path crosses a symlink (${label}): ${dirPath}`);
  if (!stat.isDirectory()) {
    throw taggedError(
      `Impeccable engine cache path is not a directory (${label}): ${dirPath}. Remove the conflicting file or set GELDMACHER_DESIGN_ENGINE_CACHE_DIR to a writable directory.`,
    );
  }
  return stat;
}

function ensurePhysicalCacheDirectory(cacheRoot, tag, platformKey) {
  const context = { tag, platformKey, cacheRoot };
  const existingRoot = assertPhysicalDirectory(cacheRoot, 'cache root', context);
  if (!existingRoot) {
    try {
      fs.mkdirSync(cacheRoot, { recursive: true });
    } catch (error) {
      throw formatCacheFsError(error, { ...context, targetPath: cacheRoot, action: 'create' });
    }
    assertPhysicalDirectory(cacheRoot, 'cache root', context);
  }
  let base;
  try {
    base = fs.realpathSync(cacheRoot);
  } catch (error) {
    throw formatCacheFsError(error, { ...context, targetPath: cacheRoot, action: 'access' });
  }
  let current = base;
  for (const [segment, label] of [[tag, 'engine tag'], [platformKey, 'platform']]) {
    current = path.join(current, segment);
    const existing = assertPhysicalDirectory(current, label, context);
    if (!existing) {
      try {
        fs.mkdirSync(current);
      } catch (error) {
        if (error?.code !== 'EEXIST') {
          throw formatCacheFsError(error, { ...context, targetPath: current, action: 'create' });
        }
      }
      assertPhysicalDirectory(current, label, context);
    }
  }
  return { base, platformDir: current };
}

function inspectCachedEngine(cacheRoot, engine, platformKey) {
  const context = { tag: engine.tag, platformKey, cacheRoot };
  const relative = engineCacheRelativePath(engine.tag, platformKey);
  const expectedPath = path.join(cacheRoot, engine.tag, platformKey, engineBinaryName(platformKey));
  const rootStat = assertPhysicalDirectory(cacheRoot, 'cache root', context);
  if (!rootStat) return { state: 'missing', file: expectedPath, cacheDir: cacheRoot, cacheRelative: relative };
  let base;
  try {
    base = fs.realpathSync(cacheRoot);
  } catch (error) {
    throw formatCacheFsError(error, { ...context, targetPath: cacheRoot, action: 'access' });
  }
  let current = base;
  for (const [segment, label] of [[engine.tag, 'engine tag'], [platformKey, 'platform']]) {
    current = path.join(current, segment);
    const stat = assertPhysicalDirectory(current, label, context);
    if (!stat) {
      return {
        state: 'missing',
        file: path.join(base, engine.tag, platformKey, engineBinaryName(platformKey)),
        cacheDir: base,
        cacheRelative: relative,
      };
    }
  }
  const file = path.join(current, engineBinaryName(platformKey));
  let fileStat;
  try {
    fileStat = lstatOrNull(file);
  } catch (error) {
    throw formatCacheFsError(error, { ...context, targetPath: file, action: 'access' });
  }
  if (!fileStat) return { state: 'missing', file, cacheDir: base, cacheRelative: relative };
  if (fileStat.isSymbolicLink()) {
    throw taggedError(`Cached Impeccable engine path crosses a symlink: ${file}`);
  }
  if (!fileStat.isFile()) {
    throw taggedError(`Cached Impeccable engine path is not a regular file: ${file}`);
  }
  const asset = engine.assets[platformKey];
  let bytes;
  try {
    bytes = fs.readFileSync(file);
  } catch (error) {
    throw formatCacheFsError(error, { ...context, targetPath: file, action: 'read' });
  }
  const digest = createHash('sha256').update(bytes).digest('hex');
  if (bytes.length !== asset.size || digest !== asset.sha256) {
    throw taggedError(
      `Cached Impeccable engine failed SHA-256 or size verification (${platformKey}): expected ${asset.sha256} (${asset.size} bytes), got ${digest} (${bytes.length} bytes) at ${file}. Remove the corrupted file and retry to download the verified binary.`,
    );
  }
  // Unix execute bits are authoritative on POSIX hosts only. Windows does not use mode 0111.
  if (process.platform !== 'win32' && platformKey !== 'windows-x64' && !(fileStat.mode & 0o111)) {
    throw taggedError(
      `Cached Impeccable engine is not executable (${platformKey}): ${file}. Run chmod +x or remove the file and retry.`,
    );
  }
  return { state: 'ready', file, cacheDir: base, cacheRelative: relative };
}

export function inspectEngineCache(root, {
  platform = process.platform,
  arch = process.arch,
  env = process.env,
  cacheRoot,
} = {}) {
  const key = enginePlatformKey(platform, arch);
  if (!enginePlatforms.includes(key)) {
    throw new Error(`Unsupported Impeccable engine platform: ${key}. Supported platforms: ${enginePlatforms.join(', ')}.`);
  }
  const pin = readEnginePin(root);
  const resolvedRoot = cacheRoot ?? resolveEngineCacheRoot({ env, platform });
  const inspected = inspectCachedEngine(resolvedRoot, pin.engine, key);
  return {
    state: inspected.state,
    file: inspected.file,
    cacheDir: inspected.cacheDir,
    cacheRelative: inspected.cacheRelative,
    engineVersion: pin.engine.version,
    engineTag: pin.engine.tag,
    platform: key,
    pluginRoot: fs.realpathSync(root),
  };
}

export function engineCachePath(root, { platform = process.platform, arch = process.arch, env = process.env, cacheRoot } = {}) {
  const key = enginePlatformKey(platform, arch);
  if (!enginePlatforms.includes(key)) {
    throw new Error(`Unsupported Impeccable engine platform: ${key}. Supported platforms: ${enginePlatforms.join(', ')}.`);
  }
  const pin = readEnginePin(root);
  const resolvedRoot = cacheRoot ?? resolveEngineCacheRoot({ env, platform });
  const pathApi = platform === 'win32' ? path.win32 : path.posix;
  return pathApi.join(resolvedRoot, pin.engine.tag, key, engineBinaryName(key));
}

function assertHttpsUrl(urlString, label) {
  let parsed;
  try {
    parsed = new URL(urlString);
  } catch {
    throw taggedError(`Invalid Impeccable engine ${label} URL: ${urlString}`);
  }
  if (parsed.protocol !== 'https:') {
    throw taggedError(`Refusing non-HTTPS Impeccable engine ${label} URL (${parsed.protocol}): ${urlString}`);
  }
  return parsed.toString();
}

async function fetchPinnedAsset({ url, tag, platformKey, targetDir, fetchImpl, timeoutMs }) {
  const deadline = Date.now() + timeoutMs;
  let currentUrl = assertHttpsUrl(url, 'download');
  for (let hop = 0; hop <= MAX_REDIRECTS; hop++) {
    const remainingMs = deadline - Date.now();
    if (remainingMs <= 0) {
      throw taggedError(
        `Timed out after ${timeoutMs}ms downloading Impeccable engine ${tag} (${platformKey}) from ${url}. Check network access or retry (or pre-populate ${targetDir} / set GELDMACHER_DESIGN_ENGINE_CACHE_DIR).`,
      );
    }
    let response;
    try {
      response = await fetchImpl(currentUrl, {
        redirect: 'manual',
        signal: AbortSignal.timeout(remainingMs),
        headers: { 'User-Agent': 'geldmacher-design' },
      });
    } catch (error) {
      if (error?.name === 'TimeoutError' || error?.name === 'AbortError') {
        throw taggedError(
          `Timed out after ${timeoutMs}ms downloading Impeccable engine ${tag} (${platformKey}) from ${url}. Check network access or retry (or pre-populate ${targetDir} / set GELDMACHER_DESIGN_ENGINE_CACHE_DIR).`,
        );
      }
      const cause = error?.cause?.message && error.cause.message !== error.message ? ` (${error.cause.message})` : '';
      throw taggedError(
        `Failed to download Impeccable engine ${tag} (${platformKey}) from ${url}: ${error?.message || String(error)}${cause}. Check network access or pre-populate the verified binary in ${targetDir} (or set GELDMACHER_DESIGN_ENGINE_CACHE_DIR).`,
      );
    }
    if (REDIRECT_STATUSES.has(response.status)) {
      response.body?.cancel?.().catch(() => {});
      const location = response.headers?.get?.('location');
      if (!location) {
        throw taggedError(`Impeccable engine download redirect missing Location header (HTTP ${response.status}) for ${tag} (${platformKey}).`);
      }
      if (hop === MAX_REDIRECTS) {
        throw taggedError(`Too many redirects (${MAX_REDIRECTS}) downloading Impeccable engine ${tag} (${platformKey}) from ${url}.`);
      }
      currentUrl = assertHttpsUrl(new URL(location, currentUrl).toString(), 'redirect');
      continue;
    }
    if (!response.ok) {
      response.body?.cancel?.().catch(() => {});
      const statusText = response.statusText ? ` ${response.statusText}` : '';
      throw taggedError(
        `Failed to download Impeccable engine ${tag} (${platformKey}) from ${url}: HTTP ${response.status}${statusText}.`,
      );
    }
    return { response, deadline };
  }
  throw taggedError(`Too many redirects downloading Impeccable engine ${tag} (${platformKey}) from ${url}.`);
}

function writeCacheBytes(fd, buffer) {
  let offset = 0;
  while (offset < buffer.length) {
    const count = fs.writeSync(fd, buffer, offset, buffer.length - offset);
    if (count === 0) throw new Error('Cache write made no progress');
    offset += count;
  }
}

export async function downloadAndInstallEngine({
  root,
  platform = process.platform,
  arch = process.arch,
  env = process.env,
  cacheRoot,
  fetchImpl = globalThis.fetch,
  timeoutMs = DEFAULT_DOWNLOAD_TIMEOUT_MS,
} = {}) {
  const key = enginePlatformKey(platform, arch);
  if (!enginePlatforms.includes(key)) {
    throw new Error(`Unsupported Impeccable engine platform: ${key}. Supported platforms: ${enginePlatforms.join(', ')}.`);
  }
  const pin = readEnginePin(root);
  const asset = pin.engine.assets[key];
  const resolvedCacheRoot = cacheRoot ?? resolveEngineCacheRoot({ env, platform });

  // Fail closed immediately if a corrupted, symlinked, or non-executable artifact is already present.
  const preCheck = inspectCachedEngine(resolvedCacheRoot, pin.engine, key);
  if (preCheck.state === 'ready') {
    return {
      file: preCheck.file,
      cacheDir: preCheck.cacheDir,
      cacheRelative: preCheck.cacheRelative,
      engineVersion: pin.engine.version,
      engineTag: pin.engine.tag,
      platform: key,
      pluginRoot: fs.realpathSync(root),
      downloaded: false,
    };
  }

  const targetDir = path.join(resolvedCacheRoot, pin.engine.tag, key);
  const { response, deadline } = await fetchPinnedAsset({
    url: asset.url,
    tag: pin.engine.tag,
    platformKey: key,
    targetDir,
    fetchImpl,
    timeoutMs,
  });

  const contentLengthHeader = response.headers?.get?.('content-length');
  if (contentLengthHeader !== null && contentLengthHeader !== undefined && contentLengthHeader !== '') {
    const declaredSize = Number(contentLengthHeader);
    if (!Number.isSafeInteger(declaredSize) || declaredSize !== asset.size) {
      response.body?.cancel?.().catch(() => {});
      throw taggedError(
        `Downloaded Impeccable engine size mismatch for ${key}: expected ${asset.size} bytes, server reported ${contentLengthHeader}. Refusing to install unverified binary.`,
      );
    }
  }

  const { platformDir } = ensurePhysicalCacheDirectory(resolvedCacheRoot, pin.engine.tag, key);
  const binaryName = engineBinaryName(key);
  const finalPath = path.join(platformDir, binaryName);
  const tempPath = path.join(platformDir, `.${binaryName}.${process.pid}.${randomBytes(8).toString('hex')}.tmp`);
  const fsContext = { tag: pin.engine.tag, platformKey: key, cacheRoot: resolvedCacheRoot };

  let fd = null;
  let installed = false;
  try {
    try {
      fd = fs.openSync(tempPath, 'wx', 0o600);
    } catch (error) {
      throw formatCacheFsError(error, { ...fsContext, targetPath: tempPath, action: 'write' });
    }
    const hash = createHash('sha256');
    let written = 0;

    const writeChunk = (chunk) => {
      if (Date.now() > deadline) {
        throw taggedError(
          `Timed out after ${timeoutMs}ms downloading Impeccable engine ${pin.engine.tag} (${key}) from ${asset.url}. Check network access and retry, or pre-populate the verified binary in ${targetDir} (or set GELDMACHER_DESIGN_ENGINE_CACHE_DIR).`,
        );
      }
      const buffer = Buffer.isBuffer(chunk) ? chunk : Buffer.from(chunk);
      written += buffer.length;
      if (written > asset.size) {
        throw taggedError(
          `Downloaded Impeccable engine exceeded expected size (${asset.size} bytes) for ${key}. Refusing to install unverified binary.`,
        );
      }
      hash.update(buffer);
      try {
        writeCacheBytes(fd, buffer);
      } catch (error) {
        throw formatCacheFsError(error, { ...fsContext, targetPath: tempPath, action: 'write' });
      }
    };

    const formatStreamError = (error) => {
      if (error?.isImpeccableEngineError) return error;
      if (error?.name === 'TimeoutError' || error?.name === 'AbortError') {
        return taggedError(
          `Timed out after ${timeoutMs}ms downloading Impeccable engine ${pin.engine.tag} (${key}) from ${asset.url}. Check network access and retry, or pre-populate the verified binary in ${targetDir} (or set GELDMACHER_DESIGN_ENGINE_CACHE_DIR).`,
        );
      }
      const cause = error?.cause?.message && error.cause.message !== error.message ? ` (${error.cause.message})` : '';
      return taggedError(
        `Download of Impeccable engine ${pin.engine.tag} (${key}) from ${asset.url} was interrupted after ${written} of ${asset.size} bytes: ${error?.message || String(error)}${cause}. Check network stability and retry, or pre-populate the verified binary in ${targetDir} (or set GELDMACHER_DESIGN_ENGINE_CACHE_DIR).`,
      );
    };

    if (response.body && typeof response.body[Symbol.asyncIterator] === 'function') {
      try {
        for await (const chunk of response.body) writeChunk(chunk);
      } catch (error) {
        response.body?.cancel?.().catch(() => {});
        throw formatStreamError(error);
      }
    } else {
      let arrayBuffer;
      try {
        arrayBuffer = await response.arrayBuffer();
      } catch (error) {
        throw formatStreamError(error);
      }
      writeChunk(Buffer.from(arrayBuffer));
    }

    fs.closeSync(fd);
    fd = null;

    if (written !== asset.size) {
      throw taggedError(
        `Downloaded Impeccable engine size mismatch for ${key}: expected ${asset.size} bytes, got ${written} bytes. Refusing to install unverified binary.`,
      );
    }
    const digest = hash.digest('hex');
    if (digest !== asset.sha256) {
      throw taggedError(
        `Downloaded Impeccable engine SHA-256 mismatch for ${key}: expected ${asset.sha256}, got ${digest}. Refusing to install unverified binary.`,
      );
    }

    if (process.platform !== 'win32' && key !== 'windows-x64') {
      try {
        fs.chmodSync(tempPath, 0o755);
      } catch (error) {
        throw formatCacheFsError(error, { ...fsContext, targetPath: tempPath, action: 'set permissions on' });
      }
    }

    try {
      fs.renameSync(tempPath, finalPath);
      installed = true;
    } catch (renameError) {
      if (CONCURRENT_RENAME_ERRORS.has(renameError?.code)) {
        fs.rmSync(tempPath, { force: true });
        const concurrent = inspectCachedEngine(resolvedCacheRoot, pin.engine, key);
        if (concurrent.state === 'ready') {
          return {
            file: concurrent.file,
            cacheDir: concurrent.cacheDir,
            cacheRelative: concurrent.cacheRelative,
            engineVersion: pin.engine.version,
            engineTag: pin.engine.tag,
            platform: key,
            pluginRoot: fs.realpathSync(root),
            downloaded: false,
          };
        }
      }
      throw formatCacheFsError(renameError, { ...fsContext, targetPath: finalPath, action: 'install' });
    }
  } finally {
    if (fd !== null) {
      try { fs.closeSync(fd); } catch { /* ignore close error during cleanup */ }
    }
    if (!installed) {
      try { fs.rmSync(tempPath, { force: true }); } catch { /* ignore cleanup error */ }
    }
  }

  const verified = inspectCachedEngine(resolvedCacheRoot, pin.engine, key);
  if (verified.state !== 'ready') {
    throw taggedError(`Impeccable engine failed post-install verification at ${finalPath}.`);
  }
  return {
    file: verified.file,
    cacheDir: verified.cacheDir,
    cacheRelative: verified.cacheRelative,
    engineVersion: pin.engine.version,
    engineTag: pin.engine.tag,
    platform: key,
    pluginRoot: fs.realpathSync(root),
    downloaded: true,
  };
}

function isProcessAlive(pid) {
  if (!Number.isInteger(pid) || pid <= 0) return false;
  try {
    process.kill(pid, 0);
    return true;
  } catch (error) {
    return error?.code === 'EPERM';
  }
}

function readLockFile(lockPath) {
  let stat;
  try {
    stat = fs.lstatSync(lockPath);
    if (stat.isSymbolicLink() || !stat.isFile()) return { invalid: true, mtimeMs: stat.mtimeMs };
    const parsed = JSON.parse(fs.readFileSync(lockPath, 'utf8'));
    return { ...parsed, mtimeMs: stat.mtimeMs };
  } catch (error) {
    if (error?.code === 'ENOENT') return null;
    // A competing hook can observe the exclusive file before its JSON is complete.
    // Give it the same bounded startup grace as a lock awaiting its child PID.
    if (error instanceof SyntaxError && stat) return { pid: null, startedAt: stat.mtimeMs };
    return { invalid: true, mtimeMs: 0 };
  }
}

function isDownloadLockAlive(lockData, timeoutMs) {
  if (!lockData || lockData.invalid) return false;
  const startedAt = Number.isFinite(lockData.startedAt) ? lockData.startedAt : lockData.mtimeMs;
  const age = Date.now() - startedAt;
  if (age > timeoutMs + LOCK_STALE_GRACE_MS) return false;
  if (lockData.pid === null || lockData.pid === undefined) {
    return age <= LOCK_STARTUP_GRACE_MS;
  }
  return isProcessAlive(lockData.pid);
}

function releaseLockIfOwned(lockPath, token) {
  try {
    const current = readLockFile(lockPath);
    if (current && current.token === token) fs.rmSync(lockPath, { force: true });
  } catch { /* ignore cleanup errors */ }
}

// The detached download has no visible output. Its failure is kept beside the
// lock and reported once by the next caller, which also retries.
function takePreviousDownloadError(platformDir) {
  const errorPath = path.join(platformDir, CACHE_ERROR_FILENAME);
  try {
    if (!fs.lstatSync(errorPath).isFile()) return null;
    const message = fs.readFileSync(errorPath, 'utf8').trim();
    fs.rmSync(errorPath, { force: true });
    return message || null;
  } catch {
    return null;
  }
}

export function describeBackgroundDownload(download, outcome) {
  const verb = download.inProgress ? 'is still downloading' : 'started downloading';
  const failure = download.previousError ? ` The previous background download failed: ${download.previousError}` : '';
  return `Impeccable engine ${download.engineTag} (${download.platform}) ${verb} in the background to ${download.cacheDir}; ${outcome}.${failure}`;
}

export function startBackgroundEngineDownload(root, {
  platform = process.platform,
  arch = process.arch,
  env = process.env,
  cacheRoot,
  timeoutMs = DEFAULT_DOWNLOAD_TIMEOUT_MS,
  spawnProcess = spawn,
} = {}) {
  const key = enginePlatformKey(platform, arch);
  if (!enginePlatforms.includes(key)) {
    throw new Error(`Unsupported Impeccable engine platform: ${key}. Supported platforms: ${enginePlatforms.join(', ')}.`);
  }
  const pin = readEnginePin(root);
  const resolvedCacheRoot = cacheRoot ?? resolveEngineCacheRoot({ env, platform });
  const inspected = inspectCachedEngine(resolvedCacheRoot, pin.engine, key);
  if (inspected.state === 'ready') {
    return {
      started: false,
      inProgress: false,
      ready: true,
      file: inspected.file,
      cacheDir: inspected.cacheDir,
      engineVersion: pin.engine.version,
      engineTag: pin.engine.tag,
      platform: key,
    };
  }

  const { base, platformDir } = ensurePhysicalCacheDirectory(resolvedCacheRoot, pin.engine.tag, key);
  const lockPath = path.join(platformDir, CACHE_LOCK_FILENAME);
  const token = randomBytes(12).toString('hex');
  const fsContext = { tag: pin.engine.tag, platformKey: key, cacheRoot: resolvedCacheRoot };

  let fd = null;
  for (let attempt = 0; attempt < 2; attempt++) {
    try {
      fd = fs.openSync(lockPath, 'wx', 0o600);
      break;
    } catch (error) {
      if (error?.code !== 'EEXIST') {
        throw formatCacheFsError(error, { ...fsContext, targetPath: lockPath, action: 'lock' });
      }
      const existing = readLockFile(lockPath);
      if (isDownloadLockAlive(existing, timeoutMs)) {
        return {
          started: false,
          inProgress: true,
          ready: false,
          lockPath,
          cacheDir: base,
          engineVersion: pin.engine.version,
          engineTag: pin.engine.tag,
          platform: key,
        };
      }
      if (attempt === 0) {
        try { fs.rmSync(lockPath, { force: true }); } catch { /* retry will handle contention */ }
        continue;
      }
      return {
        started: false,
        inProgress: true,
        ready: false,
        lockPath,
        cacheDir: base,
        engineVersion: pin.engine.version,
        engineTag: pin.engine.tag,
        platform: key,
      };
    }
  }

  try {
    writeCacheBytes(fd, Buffer.from(JSON.stringify({ pid: null, startedAt: Date.now(), token })));
  } catch (error) {
    // An incomplete lock has no readable token. Only remove the file we opened.
    try {
      const owned = fs.fstatSync(fd);
      const current = fs.lstatSync(lockPath);
      if (current.dev === owned.dev && current.ino === owned.ino) fs.unlinkSync(lockPath);
    } catch { /* a missing or replaced lock belongs to another caller */ }
    throw formatCacheFsError(error, { ...fsContext, targetPath: lockPath });
  } finally {
    fs.closeSync(fd);
  }

  const previousError = takePreviousDownloadError(platformDir);
  const realRoot = fs.realpathSync(root);
  const helper = fileURLToPath(import.meta.url);
  try {
    const child = spawnProcess(
      process.execPath,
      [helper, '--fetch-locked', realRoot, platform, arch, resolvedCacheRoot, String(timeoutMs), lockPath, token],
      {
        detached: true,
        stdio: 'ignore',
        shell: false,
        windowsHide: true,
        env,
      },
    );
    child?.unref?.();
    return {
      started: true,
      inProgress: false,
      ready: false,
      pid: child?.pid ?? null,
      previousError,
      lockPath,
      cacheDir: base,
      engineVersion: pin.engine.version,
      engineTag: pin.engine.tag,
      platform: key,
    };
  } catch (error) {
    releaseLockIfOwned(lockPath, token);
    throw error;
  }
}

export async function ensureEngine(root, {
  platform = process.platform,
  arch = process.arch,
  env = process.env,
  cacheRoot,
  allowDownload = true,
  fetchImpl = globalThis.fetch,
  timeoutMs = DEFAULT_DOWNLOAD_TIMEOUT_MS,
} = {}) {
  const key = enginePlatformKey(platform, arch);
  if (!enginePlatforms.includes(key)) {
    throw new Error(`Unsupported Impeccable engine platform: ${key}. Supported platforms: ${enginePlatforms.join(', ')}.`);
  }
  const pin = readEnginePin(root);
  const resolvedCacheRoot = cacheRoot ?? resolveEngineCacheRoot({ env, platform });
  const inspected = inspectCachedEngine(resolvedCacheRoot, pin.engine, key);
  if (inspected.state === 'ready') {
    return {
      file: inspected.file,
      cacheDir: inspected.cacheDir,
      cacheRelative: inspected.cacheRelative,
      engineVersion: pin.engine.version,
      engineTag: pin.engine.tag,
      platform: key,
      pluginRoot: fs.realpathSync(root),
      downloaded: false,
    };
  }
  if (!allowDownload) {
    throw taggedError(
      `Impeccable engine ${pin.engine.tag} (${key}) is not cached at ${inspected.file} and automatic download is disabled.`,
    );
  }
  return downloadAndInstallEngine({
    root,
    platform,
    arch,
    env,
    cacheRoot: resolvedCacheRoot,
    fetchImpl,
    timeoutMs,
  });
}

export function resolveEngine(root, {
  platform = process.platform,
  arch = process.arch,
  env = process.env,
  cacheRoot,
  allowDownload = true,
  downloadTimeoutMs = DEFAULT_DOWNLOAD_TIMEOUT_MS,
} = {}) {
  const key = enginePlatformKey(platform, arch);
  if (!enginePlatforms.includes(key)) {
    throw new Error(`Unsupported Impeccable engine platform: ${key}. Supported platforms: ${enginePlatforms.join(', ')}.`);
  }
  const pin = readEnginePin(root);
  const resolvedCacheRoot = cacheRoot ?? resolveEngineCacheRoot({ env, platform });
  const inspected = inspectCachedEngine(resolvedCacheRoot, pin.engine, key);
  if (inspected.state === 'ready') {
    return {
      file: inspected.file,
      cacheDir: inspected.cacheDir,
      cacheRelative: inspected.cacheRelative,
      engineVersion: pin.engine.version,
      engineTag: pin.engine.tag,
      platform: key,
      pluginRoot: fs.realpathSync(root),
      downloaded: false,
    };
  }
  if (!allowDownload) {
    throw taggedError(
      `Impeccable engine ${pin.engine.tag} (${key}) is not cached at ${inspected.file} and automatic download is disabled.`,
    );
  }

  const realRoot = fs.realpathSync(root);
  const helper = fileURLToPath(import.meta.url);
  const child = spawnSync(
    process.execPath,
    [helper, '--fetch', realRoot, platform, arch, resolvedCacheRoot, String(downloadTimeoutMs)],
    {
      encoding: 'utf8',
      timeout: downloadTimeoutMs + 2000,
      shell: false,
      env,
    },
  );
  if (child.error || child.status !== 0) {
    const assetUrl = pin.engine.assets[key].url;
    const detail = child.stderr?.trim()
      || (child.error?.code === 'ETIMEDOUT'
        ? `Timed out after ${downloadTimeoutMs}ms downloading Impeccable engine ${pin.engine.tag} (${key}) from ${assetUrl}. Check network access and retry, or set GELDMACHER_DESIGN_ENGINE_CACHE_DIR.`
        : child.error?.message)
      || `Failed to download Impeccable engine ${pin.engine.tag} (${key}) from ${assetUrl} (exit ${child.status}). Check network access or set GELDMACHER_DESIGN_ENGINE_CACHE_DIR.`;
    throw new Error(detail);
  }

  const verified = inspectCachedEngine(resolvedCacheRoot, pin.engine, key);
  if (verified.state !== 'ready') {
    throw new Error(`Impeccable engine ${pin.engine.tag} (${key}) was not found in cache after download: ${verified.file}`);
  }
  return {
    file: verified.file,
    cacheDir: verified.cacheDir,
    cacheRelative: verified.cacheRelative,
    engineVersion: pin.engine.version,
    engineTag: pin.engine.tag,
    platform: key,
    pluginRoot: realRoot,
    downloaded: true,
  };
}

const isDirectExecution = process.argv[1]
  && fs.existsSync(path.resolve(process.argv[1]))
  && fs.realpathSync(path.resolve(process.argv[1])) === fs.realpathSync(fileURLToPath(import.meta.url));

if (isDirectExecution) {
  const [mode, root, platform, arch, cacheRoot, timeoutArg, lockPath, token] = process.argv.slice(2);
  if ((mode !== '--fetch' && mode !== '--fetch-locked') || !root || !platform || !arch || !cacheRoot) {
    process.stderr.write('Usage: impeccable-engine.mjs --fetch|--fetch-locked <pluginRoot> <platform> <arch> <cacheRoot> [timeoutMs] [lockPath] [token]\n');
    process.exit(2);
  }
  const parsedTimeout = timeoutArg ? Number(timeoutArg) : DEFAULT_DOWNLOAD_TIMEOUT_MS;
  const timeoutMs = Number.isFinite(parsedTimeout) && parsedTimeout > 0 ? parsedTimeout : DEFAULT_DOWNLOAD_TIMEOUT_MS;
  if (mode === '--fetch-locked' && lockPath && token) {
    try {
      const current = readLockFile(lockPath);
      if (current && current.token === token) {
        fs.writeFileSync(lockPath, JSON.stringify({ pid: process.pid, startedAt: current.startedAt || Date.now(), token }));
      }
    } catch { /* ignore lock update failures */ }
    downloadAndInstallEngine({ root, platform, arch, cacheRoot, timeoutMs })
      .catch((error) => {
        try {
          fs.writeFileSync(path.join(path.dirname(lockPath), CACHE_ERROR_FILENAME), `${error.message}\n`, { flag: 'wx', mode: 0o600 });
        } catch { /* the next caller retries even without a recorded reason */ }
        process.exitCode = 1;
      })
      .finally(() => {
        releaseLockIfOwned(lockPath, token);
      });
  } else {
    downloadAndInstallEngine({ root, platform, arch, cacheRoot, timeoutMs }).catch((error) => {
      process.stderr.write(`${error.message}\n`);
      process.exit(1);
    });
  }
}
