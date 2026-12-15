#!/usr/bin/env node
import path from 'node:path';
import { realpathSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { checkCaptures } from '../../../src/check-captures.mjs';
import { resolveHost } from '../../../src/host.mjs';
import { blockedDetectionResult, runDetectorScan } from '../../../src/detector-scan.mjs';
import { diagnoseProject, inspectProject, setProjectHook, setupProject } from '../../../src/project-state.mjs';
import { readProjectContext } from '../../../src/project-context.mjs';

const pluginRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..', '..');

function parseArgs(argv) {
  const flags = new Set();
  const positionals = [];
  const targets = [];
  let host = null;
  let target;
  let afterSeparator = false;
  let parseError = null;
  for (let index = 0; index < argv.length; index += 1) {
    const arg = argv[index];
    if (afterSeparator) {
      targets.push(arg);
    } else if (arg === '--') {
      afterSeparator = true;
    } else if (arg === '--target') {
      target = argv[++index];
      if (!target || target.startsWith('--')) { parseError = '--target requires a project or app path.'; break; }
    } else if (arg.startsWith('--target=')) {
      target = arg.slice('--target='.length);
      if (!target) { parseError = '--target requires a project or app path.'; break; }
    } else if (arg === '--host') {
      host = argv[++index];
      if (!host) {
        parseError = '--host requires agent-plugin, cursor, codex, or opencode.';
        break;
      }
    } else if (arg.startsWith('--host=')) {
      host = arg.slice('--host='.length);
    } else if (arg.startsWith('--')) {
      flags.add(arg);
    } else {
      positionals.push(arg);
    }
  }
  return {
    command: positionals[0] || 'status',
    action: positionals[1],
    extraPositionals: positionals.slice(2),
    flags,
    host,
    target,
    targets,
    hasSeparator: afterSeparator,
    parseError,
  };
}

function output(value, exitCode = 0, compact = false) {
  process.stdout.write(`${JSON.stringify(value, null, compact ? 0 : 2)}\n`);
  return exitCode;
}

export function runDesignCli(argv = process.argv.slice(2), options = {}) {
  const { command, action, extraPositionals, flags, host: explicitHost, target, targets, hasSeparator, parseError } = parseArgs(argv);
  const projectRoot = process.cwd();
  if (command === 'check-captures') {
    try {
      if (parseError || target !== undefined || action !== undefined || [...flags].some(flag => flag !== '--json')) {
        throw new Error(parseError || 'Usage: check-captures [--json] [-- <desktop> <mobile> [other...]]');
      }
      resolveHost(explicitHost);
      const result = checkCaptures(projectRoot, hasSeparator ? targets : undefined);
      return output(result, result.status === 'ready-for-review' ? 0 : result.status === 'recapture' ? 2 : 1);
    } catch (error) {
      return output({ status: 'unverified', captures: [], reason: error.message }, 1);
    }
  }
  if (command === 'detect') {
    const unsupportedFlags = [...flags].filter((flag) => flag !== '--json');
    if (parseError || target !== undefined || !hasSeparator || action || extraPositionals.length > 0 || unsupportedFlags.length > 0) {
      const result = blockedDetectionResult({
        host: explicitHost,
        projectRoot,
        targets: [],
        pluginRoot,
        code: parseError ? 'invalid-option' : unsupportedFlags.length > 0 ? 'unsupported-option' : 'target-separator-required',
        message: parseError || (unsupportedFlags.length > 0
          ? `detect does not support option ${unsupportedFlags[0]}.`
          : 'Use detect -- <target> [target…]; targets must follow the explicit -- separator.'),
      });
      return output(result.envelope, result.exitCode);
    }
    const detectorRunner = options.detectorRunner || runDetectorScan;
    const result = detectorRunner({
      projectRoot,
      targets,
      pluginRoot,
      host: explicitHost,
      runtime: options.runtime,
    });
    return output(result.envelope, result.exitCode);
  }

  if (parseError) throw new Error(parseError);
  const host = resolveHost(explicitHost);
  const lifecycleOptions = { pluginRoot, host };
  const checkWriter = command === 'setup' || command === 'checks';
  if (checkWriter || command === 'status' || command === 'diagnose') {
    const allowed = ['--json'];
    if (checkWriter) allowed.push('--apply', '--without-hook');
    if (command === 'diagnose') allowed.push('--compact');
    if ([...flags].some(flag => !allowed.includes(flag)) || action !== undefined || extraPositionals.length || hasSeparator) {
      const extra = allowed.slice(1).map(flag => ` [${flag}]`).join('');
      throw new Error(`${command}${checkWriter ? '' : ' is read-only'}. Usage: ${command} [--host <host>] [--target <path>] [--json]${extra}.`);
    }
    Object.assign(lifecycleOptions, { target, contextReader: options.contextReader || readProjectContext });
  } else if (target !== undefined) throw new Error('--target is supported only for setup, checks, status and diagnose.');
  if (command === 'status') return output(inspectProject(projectRoot, lifecycleOptions));
  if (command === 'doctor') throw new Error('Use diagnose for Design integration diagnostics. Invoke doctor through the Impeccable skill.');
  if (command === 'diagnose') {
    const diagnosis = diagnoseProject(projectRoot, lifecycleOptions);
    if (!flags.has('--compact')) return output(diagnosis);
    const { hook, readiness } = diagnosis;
    return output({ host, hook, readiness }, 0, true);
  }
  if (checkWriter) {
    return output(setupProject(projectRoot, { ...lifecycleOptions, apply: flags.has('--apply'), enableHook: !flags.has('--without-hook') }));
  }
  if (flags.has('--compact')) throw new Error('--compact applies only to diagnose.');
  if (command === 'hook' && ['on', 'off'].includes(action)) {
    const written = setProjectHook(projectRoot, action === 'on', lifecycleOptions);
    return output({ written, enabled: inspectProject(projectRoot, lifecycleOptions).hook.enabled, host });
  }
  throw new Error(`Unknown command: ${command}${action ? ` ${action}` : ''}`);
}

const direct = process.argv[1]
  && realpathSync(path.resolve(process.argv[1])) === realpathSync(fileURLToPath(import.meta.url));
if (direct) {
  try {
    process.exitCode = runDesignCli();
  } catch (error) {
    process.stderr.write(`Design CLI error: ${error.message}\n`);
    process.exitCode = 1;
  }
}
