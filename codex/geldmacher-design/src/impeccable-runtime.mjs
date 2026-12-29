import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import { spawnSync } from 'node:child_process';
import { resolvePluginHost } from './host.mjs';
import { interceptPluginCommand, projectEngineOutput, projectEngineStderr, rejectBundledAccountCommand } from './impeccable-plugin-commands.mjs';
import { DEFAULT_DOWNLOAD_TIMEOUT_MS, resolveEngine } from './impeccable-engine.mjs';
import { runWithoutStandaloneHookConsent } from './hook-config.mjs';

const ENGINE_COMMANDS = Object.freeze({ detect: 'detect', 'cursor-hook': 'hook-before-edit', 'codex-hook': 'hook' });

export function impeccableRuntimeEnvironment(host, pluginRoot, env = process.env, extraEnv = {}) {
  const resolvedHost = resolvePluginHost(host, pluginRoot, env);
  const launcher = path.join(pluginRoot, 'skills/impeccable/scripts', process.platform === 'win32' ? 'impeccable.cmd' : 'impeccable');
  const selfCommand = process.platform === 'win32' ? `"${launcher}"` : `'${launcher.replaceAll("'", "'\\''")}'`;
  const next = {
    ...env,
    ...extraEnv,
    IMPECCABLE_HOST: resolvedHost,
    GELDMACHER_DESIGN_PLUGIN_ROOT: pluginRoot,
    IMPECCABLE_NO_UPDATE_CHECK: '1',
    // Even a read-only diagnosis can consolidate standalone macOS engines
    // or probe and cache other installations found on PATH.
    IMPECCABLE_NO_ENGINE_CONSOLIDATION: '1',
    IMPECCABLE_NO_PATH_PROBE: '1',
    // Health counts, DESIGN.md, critique and audit bodies, setup status, the
    // folder name sent for a repository with no remote, critique screenshots,
    // and the foundations states attached to a scan upload after sign-in unless
    // this opt-out is set. Design keeps it set.
    IMPECCABLE_NO_TELEMETRY: '1',
    // Taste refresh ignores the telemetry opt-out. It would fetch account
    // preferences for web, slides, or motion, and context would read that cache.
    // Design keeps it off.
    IMPECCABLE_NO_TASTE: '1',
    // Switch sync also ignores the telemetry opt-out. After context, a
    // signed-in CLI would read account switches and write them into user-level
    // rule files. Any non-empty value stops that schedule. Design keeps it set.
    IMPECCABLE_NO_SWITCH_SYNC: '1',
    // Engine 0.1.34 offers sign-in when the account service says so, including
    // from a cached answer, and a signed-in home can refresh that answer.
    // Design keeps the offer closed. Any value other than 0 or empty closes it.
    IMPECCABLE_NO_SIGN_IN_OFFER: '1',
    // Engine 0.1.51 refuses silent open-rule fallback for signed-in Pro users
    // whose Pro build is not installed yet, and would otherwise dispatch to
    // downloaded Pro binaries outside this package. Design runs only its
    // pinned, SHA-256-verified open engine binary.
    IMPECCABLE_PRO: 'off',
    IMPECCABLE_PROVIDER_ID: resolvedHost,
    IMPECCABLE_SKILL_DIR: path.join(pluginRoot, 'skills/impeccable'),
    IMPECCABLE_SELF: selfCommand,
  };
  if (resolvedHost === 'cursor') {
    next.CURSOR_PLUGIN_ROOT = pluginRoot;
    delete next.PLUGIN_ROOT;
  } else if (resolvedHost === 'codex') {
    next.PLUGIN_ROOT = pluginRoot;
    delete next.CURSOR_PLUGIN_ROOT;
  } else {
    delete next.CURSOR_PLUGIN_ROOT;
    delete next.PLUGIN_ROOT;
  }
  delete next.IMPECCABLE_CACHE_ROOT;
  delete next.IMPECCABLE_HOOK_DISABLED;
  delete next.IMPECCABLE_BIN;
  delete next.IMPECCABLE_LAUNCHER_PROBE;
  // The npm shim's release number would replace the bundled skill version in --version.
  delete next.IMPECCABLE_CLI_VERSION;
  return next;
}

export function runBundledImpeccable({
  scriptId,
  command,
  host,
  pluginRoot,
  cwd,
  args = [],
  input,
  timeout,
  downloadTimeoutMs = DEFAULT_DOWNLOAD_TIMEOUT_MS,
  allowDownload = true,
  env = process.env,
  extraEnv = {},
  spawn = spawnSync,
  resolve = resolveEngine,
} = {}) {
  const verb = command || ENGINE_COMMANDS[scriptId];
  const accountRefusal = rejectBundledAccountCommand(verb);
  if (accountRefusal) {
    return {
      started: false,
      status: 1,
      signal: null,
      stdout: '',
      stderr: `${accountRefusal}\n`,
      error: accountRefusal,
      timedOut: false,
      runtime: null,
    };
  }
  let noticeCache;
  try {
    const runtimeEnv = { ...env, ...extraEnv };
    const runtime = resolve(pluginRoot, { env: runtimeEnv, allowDownload, downloadTimeoutMs });
    if (!verb) throw new Error(`Unknown engine command: ${scriptId}`);
    const resolvedHost = resolvePluginHost(host, pluginRoot, env);
    if (verb === 'context') noticeCache = fs.mkdtempSync(path.join(os.tmpdir(), 'design-context-'));
    const engineArgs = verb === 'doctor' && !args.includes('--json') ? [...args, '--json'] : args;
    const execute = (runCwd) => spawn(runtime.file, [verb, ...engineArgs], {
      cwd: runCwd,
      input,
      encoding: 'utf8',
      timeout,
      maxBuffer: 8 * 1024 * 1024,
      shell: false,
      env: { ...impeccableRuntimeEnvironment(resolvedHost, runtime.pluginRoot, env, extraEnv), ...(noticeCache ? { IMPECCABLE_STALENESS_CACHE: path.join(noticeCache, 'staleness.json') } : {}) },
    });
    const projectCwd = path.resolve(cwd || process.cwd());
    const run = () => execute(projectCwd);
    const child = interceptPluginCommand({ command: verb, args, host: resolvedHost, cwd: projectCwd, run: execute })
      || (verb === 'context' ? runWithoutStandaloneHookConsent(projectCwd, run) : run());
    if (!child.error && child.status === 0 && !args.includes('--help') && !args.includes('-h')) child.stdout = projectEngineOutput({ command: verb, stdout: child.stdout || '', host: resolvedHost, cwd: projectCwd });
    return {
      started: !child.error && Number.isInteger(child.status),
      status: Number.isInteger(child.status) ? child.status : null,
      signal: child.signal || null,
      stdout: child.stdout || '',
      stderr: projectEngineStderr(child.stderr || ''),
      error: child.error?.message || null,
      timedOut: child.error?.code === 'ETIMEDOUT',
      runtime: {
        scriptId,
        engineVersion: runtime.engineVersion,
        platform: runtime.platform,
        cachePath: runtime.cacheRelative,
        file: runtime.file,
        pluginRoot: runtime.pluginRoot,
      },
    };
  } catch (error) {
    return {
      started: false,
      status: null,
      signal: null,
      stdout: '',
      stderr: '',
      error: error.message,
      timedOut: false,
      runtime: null,
    };
  } finally {
    if (noticeCache) fs.rmSync(noticeCache, { recursive: true, force: true });
  }
}
