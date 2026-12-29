import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import { randomUUID } from 'node:crypto';
import { readHookActivation, detectProjectConflicts } from './project-state.mjs';
import { configNames, configPath, readConfig, writeConfig, applyHookActivation } from './hook-config.mjs';

const subagentDirectives = new Set([
  "SUBAGENT_AUTHORIZATION: If your harness gates subagent or agent-tool use on an explicit user request, the user's invocation of this skill is that request for the skill's shipped subagents; spawn them where a reference file directs, without re-asking. Substitute an in-thread pass only when the tool surface has no subagent capability at all, and disclose the substitution in one line.",
  "SUBAGENT_AUTHORIZATION: Invoking this skill authorizes spawning its shipped subagents where reference files direct without re-asking. Substitute an in-thread pass only when no subagent tool exists, and disclose that substitution in one line.",
]);
function isSubagentDirective(section) {
  return subagentDirectives.has(section.trim());
}
const inlineDirective = 'DEGRADED_ROLE_DIRECTIVE: Agent Plugins v1 provides no native hooks or subagents. Load the matching reference/degraded role contract and perform it inline; disclose this limitation.';
const blocked = new Set(['skills', 'help', 'install', 'link', 'update', 'check', 'pin', 'unpin']);
const accountCommands = new Set(['login', 'logout', 'whoami', 'health', 'health-design-refresh', 'design-refresh', 'design-file-refresh', 'critiques', 'critiques-refresh', 'setup', 'setup-report', 'pro', 'pro-refresh', 'sign-in-offer-refresh', 'plan-refresh', 'world', 'walkthrough', 'loop', 'taste', 'taste-refresh', 'status', 'switches', 'switches-refresh', 'agent-lines', 'agent-lines-refresh', 'uploads', 'mcp', 'critique-frames', 'journeys', 'try', '--local', '--staging']);
export const ACCOUNT_COMMAND_REFUSAL = 'Design does not sign in to an Impeccable account, download a catalog world, read or refresh account taste, record a taste note, upload DESIGN.md, critique reports, critique screenshots, scan counts, setup status, or screen recordings, turn an upload kind on, connect coding agents to Loop, sync account switches into rule files, or start the account MCP server. This command is unavailable.';
export const LOCAL_ONLY_SAVE_NOTE = 'Not saved to Impeccable: Design keeps this report on this machine.';
const uploadKind = 'scan|health|design|critiques|screenshots|prototypes|setup';
const uploadEnablement = new RegExp(`^(?:Not saved to Impeccable: (?:IMPECCABLE_NO_TELEMETRY|DO_NOT_TRACK) is set\\. Unset (?:IMPECCABLE_NO_TELEMETRY|DO_NOT_TRACK) to enable saving\\.|Not saved to Impeccable: "telemetry": false in .+\\. Set telemetry to true in that file to enable saving\\.|Not sent to Impeccable: (?:${uploadKind}) is off\\. To choose what's sent: impeccable uploads|Not sent to Impeccable: .+ is off\\. Turn it on in (?:Settings \\(.+\\)|your Impeccable account Settings)\\.|Nothing is sent until you turn it on in your own terminal: impeccable uploads on (?:${uploadKind})|Nothing is sent to Impeccable from this machine until you choose what: impeccable uploads|Sent to Impeccable from this machine: .+\\. To change: impeccable uploads)$`);

export function suppressUploadEnablement(text) {
  const normalized = String(text).replace(/\r\n/g, '\n');
  const ending = normalized.endsWith('\n') ? '\n' : '';
  const body = ending ? normalized.slice(0, -1) : normalized;
  if (!body) return normalized;
  return `${body.split('\n').map((line) => uploadEnablement.test(line) ? LOCAL_ONLY_SAVE_NOTE : line).join('\n')}${ending}`;
}

// Engine 0.1.56 announces a takeover by the newest standalone engine. Design
// always runs its pinned engine, so that notice does not describe this run.
const engineChangeNotice = /^Impeccable's engine is now \d+\.\d+\.\d+ \(was \d+\.\d+\.\d+\)\. Agents already running keep \d+\.\d+\.\d+ until they restart\.(?:\n|$)/gm;
export function projectEngineStderr(text) {
  return suppressUploadEnablement(text).replace(engineChangeNotice, '');
}

export function createTextLineFilter(write, transform = projectEngineStderr) {
  let pending = '';
  const emit = (line) => write(transform(line));
  return {
    push(chunk) {
      pending += chunk;
      let end;
      while ((end = pending.indexOf('\n')) >= 0) {
        emit(pending.slice(0, end + 1));
        pending = pending.slice(end + 1);
      }
    },
    finish() {
      if (pending) {
        emit(pending);
        pending = '';
      }
    },
  };
}
export function rejectBundledAccountCommand(command) {
  return accountCommands.has(command) ? ACCOUNT_COMMAND_REFUSAL : null;
}
export function interceptPluginCommand({ command, args, host, cwd, run }) {
  if (blocked.has(command)) throw new Error('Standalone installation, shortcuts and self-update are disabled. Use the Design maintainer workflow.');
  if (command === 'doctor' && (args.includes('--help') || args.includes('-h'))) return { status: 0, stdout: 'Usage: bundled impeccable doctor [--json] [--target <path>]\nReport project drift and plugin configuration. Read-only; review and authorize project migrations separately.\n', stderr: '' };
  if (command === 'doctor' && args.includes('--fix')) throw new Error('Plugin doctor is read-only. Review and explicitly authorize project migration edits separately.');
  const directIgnore = ['ignore', 'ignores'].includes(command);
  if (!directIgnore && !['hooks', 'hook-admin'].includes(command)) return null;
  const action = (args[0] || 'status').toLowerCase();
  const activation = readHookActivation(cwd);
  const hooksUnavailable = host === 'agent-plugin' || host === 'opencode';
  if (!directIgnore && action === 'status') return { status: 0, stdout: `${JSON.stringify({ host, hook: hooksUnavailable ? { state: 'unavailable', enabled: false } : activation, conflicts: detectProjectConflicts(cwd, { host }) })}\n`, stderr: '' };
  if (activation.state === 'malformed') throw new Error('Malformed configuration requires deliberate repair.');
  const configs = Object.fromEntries(configNames.map((name) => [name, readConfig(cwd, name)]));
  if (!directIgnore && ['on', 'off', 'reset'].includes(action)) {
    if (host === 'agent-plugin') throw new Error('Agent Plugins v1 has no native hooks.');
    if (host === 'opencode') throw new Error('The OpenCode 2.1.2 package has no Design hook adapter.');
    if (args.length > 1) throw new Error('Unexpected hook lifecycle arguments.');
    if (action === 'on' && detectProjectConflicts(cwd, { host }).some((item) => item.severity === 'conflict')) throw new Error('Hook activation conflicts with a project installation.');
    if (action === 'reset') {
      for (const name of configNames) {
        const value = configs[name];
        if (!value) continue;
        delete value.hook;
        delete value.detector;
        writeConfig(cwd, name, value);
      }
    } else {
      applyHookActivation(cwd, action === 'on');
    }
    if (action === 'reset') for (const name of ['hook.cache.json', 'hook.pending.json']) fs.rmSync(configPath(cwd, name), { force: true });
    return { status: 0, stdout: `Plugin hooks ${action}; only .impeccable/ changed.\n`, stderr: '' };
  }
  if (!directIgnore && !['ignore-rule', 'ignore-file', 'ignore-value'].includes(action)) throw new Error(`Unknown hook action: ${action}`);
  // Upstream local-ignore administration writes Git exclusions. Run its exact
  // parser in an owned scratch project and transfer only canonical config files.
  const scratch = fs.mkdtempSync(path.join(os.tmpdir(), 'design-ignore-'));
  try {
    for (const name of configNames) if (configs[name]) writeConfig(scratch, name, configs[name]);
    const result = run(scratch);
    if (result.status === 0) for (const name of configNames) {
      const next = readConfig(scratch, name);
      if (next && JSON.stringify(next) !== JSON.stringify(configs[name])) writeConfig(cwd, name, next);
    }
    return { ...result, stdout: result.stdout.replaceAll(scratch, cwd) };
  } finally { fs.rmSync(scratch, { recursive: true, force: true }); }
}

function resolvedProject(report) {
  if (typeof report.projectRoot !== 'string' || !path.isAbsolute(report.projectRoot)) throw new Error('Unknown engine project resolution.');
  // Engine 0.1.42 omits repoRoot when it is the same directory as projectRoot.
  const repoRoot = report.repoRoot == null ? report.projectRoot : report.repoRoot;
  if (typeof repoRoot !== 'string' || !path.isAbsolute(repoRoot)) throw new Error('Unknown engine project resolution.');
  const root = fs.realpathSync(report.projectRoot);
  const repo = fs.realpathSync(repoRoot);
  const relative = path.relative(repo, root);
  if (!fs.statSync(root).isDirectory() || relative === '..' || relative.startsWith(`..${path.sep}`) || path.isAbsolute(relative)) throw new Error('Engine project resolution escapes its repository.');
  return root;
}

const selectionInstructions = 'Show each app with its productStatus/productPath and designStatus/designPath so the user can see child overrides, inherited root files, fallback files, or missing files before choosing. Ask the user which app Impeccable should use, then rerun Impeccable helper commands from that child app cwd using this same scripts directory. Use `--target <path>` only as a fallback when changing cwd is not possible, or when the user explicitly named a file/path.';
const migrationInstruction = 'By severity: `auto` is a migration the next write to that file performs anyway, so apply it then and do not raise it with the user.';
const compactMigrationInstruction = 'Apply `auto` migrations on the next write without mentioning them; `mention` and `route` surface only through the fixed sentence above (doctor owns their details and fixes).';
const migrationPolicy = 'By severity: `auto` describes a proposed mechanical migration. Report its scope and obtain explicit user authorization before changing project context; never migrate it automatically.';
const compactMigrationPolicy = 'By severity: `auto` describes a proposed mechanical migration. Report its scope and obtain explicit user authorization before changing project context; never migrate it automatically. `mention` and `route` stay visible; doctor owns their details.';
const hookConflictFix = 'Report the project-local hook manifest conflict. Preserve the manifest; review and explicitly authorize any separate repair. Plugin hook administration changes only .impeccable/ configuration.';
const preEditGateFix = 'Design registers a pre-write adapter (host key cursor, event preToolUse). Do not move that entry to postToolUse, and do not run doctor --fix or update to migrate it.';

export function projectFindings(findings, host, { compact = false } = {}) {
  return findings.flatMap((finding) => {
    // The pinned engine reports every project without a host manifest. Design
    // registers its own adapters and does not install that manifest.
    if (finding?.id === 'hook-not-installed') return [];
    const projected = projectMaintenanceFinding(finding, { compact });
    if (host === 'agent-plugin' && typeof projected.fix === 'string') return [{ ...projected, fix: portableInstruction(projected.fix) }];
    return [projected];
  });
}

function projectMaintenanceFinding(finding, { compact = false } = {}) {
  if (!finding || typeof finding.id !== 'string') throw new Error('Unknown engine maintenance finding format.');
  if (finding.path != null && typeof finding.path !== 'string') throw new Error('Unknown engine maintenance finding format.');
  const hasFix = typeof finding.fix === 'string';
  // Doctor reports keep a fix sentence. Compact staleness entries may be only
  // an id and a path, but that shorter shape never skips a guarded finding.
  if (!compact && !hasFix && finding.severity !== 'auto' && !['hook-script-missing', 'hook-enabled-conflict', 'cursor-hook-pre-edit-gate'].includes(finding.id)) {
    throw new Error('Unknown engine maintenance finding format.');
  }
  if (finding.id === 'hook-script-missing' || finding.id === 'hook-enabled-conflict') return { ...finding, fix: hookConflictFix };
  if (finding.id === 'cursor-hook-pre-edit-gate') return { ...finding, severity: 'mention', fix: preEditGateFix };
  if (finding.severity === 'auto') {
    if (!['legacy-live-state', 'design-sidecar-legacy-path'].includes(finding.id) || !hasFix || !finding.fix.endsWith('No user decision is needed.')) throw new Error('Unknown engine migration proposal format.');
    return { ...finding, fix: finding.fix.replace('No user decision is needed.', 'This is a proposal only. Preview the exact file changes and obtain explicit user authorization before applying them.') };
  }
  return { ...finding };
}

function portableInstruction(text) {
  const liveRole = 'Delegate the source edits to the impeccable_manual_edit_applier subagent when available (pass cwd, scripts path, event id, page URL, chunk/deadline, batch, evidencePath); it must not poll or reply.';
  text = text.replaceAll(liveRole, 'Load reference/degraded/manual-edit-applier.md and follow the role inline (pass cwd, scripts path, event id, page URL, chunk/deadline, batch, evidencePath); the inline role must not poll or reply.');
  text = text.replace(/([` ])(?:\$|\/)impeccable(?= )/g, '$1operation:');
  if (text.includes('SUBAGENT_AUTHORIZATION:') || /(?:spawn|delegate)[^\n]*subagent/i.test(text)) throw new Error('Engine emitted an unsupported portable role directive.');
  return text;
}

function portableLiveRecord(stdout) {
  if (!/^\s*[{[]/.test(stdout)) {
    // Legacy plain role directives are still guarded; progress/help is not data
    // to rewrite. Current live verdicts carry their instructions in JSON.
    return /^\s*(?:SUBAGENT_AUTHORIZATION:|(?:spawn|delegate)[^\n]*subagent)/i.test(stdout)
      ? portableInstruction(stdout) : stdout;
  }
  let report;
  try { report = JSON.parse(stdout); }
  catch { throw new Error('Engine emitted invalid or incomplete live JSON.'); }
  // live/live-poll own the root field; live-generate also owns event._instructions.
  // Never recurse into project context, source snippets or browser/user payloads.
  for (const record of [report, report?.event]) {
    if (!record || !Object.hasOwn(record, '_instructions')) continue;
    if (typeof record._instructions !== 'string') throw new Error('Unknown engine live instruction format.');
    record._instructions = portableInstruction(record._instructions);
  }
  return JSON.stringify(report) + (stdout.endsWith('\n') ? '\n' : '');
}

// Frame pretty JSON and newline-delimited events before projecting instructions.
// Native hosts retain the existing line-streaming behavior.
export function createEngineOutputStream({ command, host, cwd, write, passthrough = false }) {
  const portableLive = host === 'agent-plugin' && /^live(?:-|$)/.test(command);
  let pending = '', record = '', depth = 0, quoted = false, escaped = false;
  const emit = (line) => {
    if (passthrough) { write(line.replace(/\r\n/g, '\n')); return; }
    if (!portableLive) { write(projectEngineOutput({ command, host, cwd, stdout: line })); return; }
    if (!record && !/^\s*[{[]/.test(line)) { write(portableLiveRecord(line)); return; }
    record += line;
    for (const char of line) {
      if (quoted) {
        if (escaped) escaped = false;
        else if (char === '\\') escaped = true;
        else if (char === '"') quoted = false;
      } else if (char === '"') quoted = true;
      else if (char === '{' || char === '[') depth++;
      else if (char === '}' || char === ']') depth--;
    }
    if (depth <= 0 && !quoted) {
      write(portableLiveRecord(record));
      record = ''; depth = 0;
    }
  };
  return {
    push(chunk) {
      pending += chunk;
      let end;
      while ((end = pending.indexOf('\n')) >= 0) {
        emit(pending.slice(0, end + 1));
        pending = pending.slice(end + 1);
      }
    },
    finish() {
      if (pending) { emit(pending); pending = ''; }
      if (record) throw new Error('Engine emitted invalid or incomplete live JSON.');
    },
  };
}

// The engine embeds these files verbatim (trimmed) before its resolution record.
// Protect complete byte spans, including Markdown separators or directive examples.
const contextSeparator = '\n\n---\n\n';

function contextHeadingAt(stdout, cursor, limit, heading) {
  let from = cursor;
  while (from <= limit) {
    const start = stdout.indexOf(heading, from);
    if (start < 0 || start > limit) return -1;
    if (start === 0 || stdout.startsWith(contextSeparator, start - contextSeparator.length)) return start;
    from = start + heading.length;
  }
  return -1;
}

function contextSectionEnd(stdout, start, limit) {
  const next = stdout.indexOf(contextSeparator, start);
  return next < 0 || next > limit ? limit : next;
}

function contextSections(stdout) {
  return stdout.split('\n\n---\n\n');
}

function resolvedContextPayload(section) {
  if (section.startsWith('RESOLVED_CONTEXT:\n')) return section.slice('RESOLVED_CONTEXT:\n'.length).trim();
  if (section.startsWith('RESOLVED_CONTEXT: ')) return section.slice('RESOLVED_CONTEXT: '.length).trim();
  return null;
}

function findResolvedRecords(stdout) {
  const boundary = '\n\n---\n\n';
  const parts = contextSections(stdout);
  const records = [];
  let cursor = 0;
  for (let index = 0; index < parts.length; index += 1) {
    const part = parts[index];
    const payload = resolvedContextPayload(part);
    if (payload) {
      try {
        const report = JSON.parse(payload);
        records.push({ index: index === 0 ? 0 : cursor - boundary.length, report });
      } catch { /* an embedded example is not the engine record */ }
    }
    cursor += part.length + (index < parts.length - 1 ? boundary.length : 0);
  }
  return records;
}

function protectProjectContext(stdout, cwd) {
  const records = findResolvedRecords(stdout);
  if (!records.length) throw new Error('Unknown engine context resolution format.');
  const record = records.at(-1);
  const report = record.report;
  resolvedProject(report);
  const spans = [];
  let cursor = 0;
  const files = [
    [report.productPath, '# PRODUCT.md', [
      `# PRODUCT.md (sections; full file: ${report.productPath})`,
      `# PRODUCT.md\n\nDOCUMENT_NOT_INLINED: ${report.productPath}`,
    ]],
    [report.designPath, '# DESIGN.md', [
      `# DESIGN.md (map; full file: ${report.designPath})`,
      `# DESIGN.md (map; ${report.designPath})`,
      `# DESIGN.md\n\nDOCUMENT_NOT_INLINED: ${report.designPath}`,
    ]],
    [report.surfaceBriefPath, `# SURFACE BRIEF (${report.surfaceBriefPath})`, [
      `# SURFACE BRIEF (${report.surfaceBriefPath})\n\nDOCUMENT_NOT_INLINED: ${report.surfaceBriefPath}`,
    ]],
  ];
  for (const [file, heading, summaries] of files) {
    if (file == null) continue;
    if (typeof file !== 'string') throw new Error('Unknown engine context file path.');
    // Engine context paths are relative to its invocation cwd, including inherited files.
    const body = fs.readFileSync(path.resolve(cwd, file), 'utf8').trim();
    if (!body) continue;
    const full = `${heading}\n\n${body}`;
    const fullStart = contextHeadingAt(stdout, cursor, record.index, full);
    const summaryHeading = summaries.find((item) => contextHeadingAt(stdout, cursor, record.index, item) >= 0);
    const start = fullStart >= 0 ? fullStart : (summaryHeading ? contextHeadingAt(stdout, cursor, record.index, summaryHeading) : -1);
    if (start < 0) throw new Error('Engine project context differs from its resolved file.');
    const end = fullStart >= 0 ? start + full.length : contextSectionEnd(stdout, start, record.index);
    if (end > record.index) throw new Error('Engine project context differs from its resolved file.');
    cursor = end;
    spans.push({ start, block: stdout.slice(start, end), token: `PROJECT_CONTEXT_${randomUUID()}` });
  }
  for (const span of spans.sort((a, b) => b.start - a.start)) stdout = stdout.slice(0, span.start) + span.token + stdout.slice(span.start + span.block.length);
  return { stdout, tokens: new Set(spans.map(span => span.token)), restore: text => spans.reduce((value, span) => value.replace(span.token, () => span.block), text) };
}

function jsonArrayEnd(text) {
  let depth = 0;
  let inString = false;
  let escape = false;
  for (let index = 0; index < text.length; index += 1) {
    const character = text[index];
    if (inString) {
      if (escape) escape = false;
      else if (character === '\\') escape = true;
      else if (character === '"') inString = false;
      continue;
    }
    if (character === '"') inString = true;
    else if (character === '[') depth += 1;
    else if (character === ']') {
      depth -= 1;
      if (depth === 0) return index;
    }
  }
  return -1;
}

function projectStaleSection(section, host) {
  const multiline = section.startsWith('CONTEXT_STALE:\n');
  const payload = multiline ? section.slice('CONTEXT_STALE:\n'.length) : section.startsWith('CONTEXT_STALE: ') ? section.slice('CONTEXT_STALE: '.length) : null;
  if (payload == null || !payload.trimStart().startsWith('[')) throw new Error('Unknown engine staleness payload format.');
  const end = jsonArrayEnd(payload.trimStart());
  if (end < 0) throw new Error('Unknown engine staleness payload format.');
  const leading = payload.length - payload.trimStart().length;
  const findings = JSON.parse(payload.slice(leading, leading + end + 1));
  if (!Array.isArray(findings)) throw new Error('Unknown engine staleness findings format.');
  const prose = payload.slice(leading + end + 1);
  if (multiline && !prose.includes(migrationInstruction)) throw new Error('Unknown engine migration instruction format.');
  if (!multiline && !prose.includes(compactMigrationInstruction)) throw new Error('Unknown engine migration instruction format.');
  const projected = projectFindings(findings, host, { compact: true });
  if (!projected.length) return '';
  const policy = prose
    .replace(migrationInstruction, migrationPolicy)
    .replace(compactMigrationInstruction, compactMigrationPolicy)
    .replace('They are already throttled, so say them plainly rather than hedging about whether they matter.', 'Report them once per task; the plugin isolates the notice cache for each invocation.');
  return `CONTEXT_STALE:\n${JSON.stringify(projected, null, 2)}${policy}`;
}

const accountHelpLine = /^  (?:login|logout|whoami|health|world|walkthrough|status|switches|mcp|taste|uploads)\b.*$/;
export function projectEngineOutput({ command, stdout, host, cwd }) {
  // Windows engine/console captures may use CRLF; projection anchors are LF-authored.
  // A telemetry opt-out used to be silent. Engine 0.1.30 prints a daily line that
  // tells the person to unset it. Design keeps the report local and drops that instruction.
  stdout = suppressUploadEnablement(stdout);
  if (command === '--help' || command === '-h') return stdout.split('\n').filter((line) => !accountHelpLine.test(line)).join('\n');
  if (command === 'context') {
    stdout = stdout.replace(/\nACCOUNT: (?:signed in|not signed in)\s*$/, '\n');
    if (stdout.startsWith('TARGET_SELECTION_REQUIRED:\n')) {
      const parts = stdout.trim().split('\n\n');
      const report = JSON.parse(parts[0].slice('TARGET_SELECTION_REQUIRED:\n'.length));
      resolvedProject(report);
      const skippedWorkspaces = parts.length === 2 && parts[1].startsWith(selectionInstructions)
        ? parts[1].slice(selectionInstructions.length) : null;
      const skippedPattern = /^ \d+ workspaces? without a UI signal \(no UI framework dependency, HTML entry, native app marker, or UI source file\) (?:is|are) not listed; reach one with `--target <path>` only when the user names it\.$/;
      if (report.targetPath !== null || !Array.isArray(report.targetCandidates) || !report.targetCandidates.length
          || !report.targetCandidates.every(item => typeof item.name === 'string' && typeof item.path === 'string')
          || skippedWorkspaces === null || (skippedWorkspaces !== '' && !skippedPattern.test(skippedWorkspaces))) throw new Error('Unknown engine target selection format.');
      return stdout;
    }
    const protectedContext = protectProjectContext(stdout, cwd);
    const sections = contextSections(protectedContext.stdout);
    const resolved = sections.filter(section => resolvedContextPayload(section) !== null);
    if (resolved.length !== 1) throw new Error('Unknown engine context resolution format.');
    const root = resolvedProject(JSON.parse(resolvedContextPayload(resolved[0])));
    // Engine 0.1.51 removed SUBAGENT_AUTHORIZATION from context; reject any
    // unrecognized directive form and still emit DEGRADED_ROLE_DIRECTIVE on portable hosts.
    if (sections.some(section => !protectedContext.tokens.has(section) && section.trimStart().startsWith('SUBAGENT_AUTHORIZATION:') && !isSubagentDirective(section))) {
      throw new Error('Unknown engine context authorization format.');
    }
    const hadSubagentDirective = sections.some(section => isSubagentDirective(section));
    const activation = readHookActivation(root);
    const projectedSections = sections.map(section => {
      if (isSubagentDirective(section) && host === 'agent-plugin') return inlineDirective;
      if (section.startsWith('CONTEXT_STALE:')) {
        section = projectStaleSection(section, host);
        if (!section) return '';
      }
      if (activation.enabled && (host === 'cursor' || host === 'codex') && !detectProjectConflicts(root, { host }).length
          && section.startsWith('MANUAL_DETECTOR_REQUIRED: No automatic Impeccable design hook is active this session. ')) {
        return `PLUGIN_DETECTOR: The ${host} adapter is configured (${host === 'cursor' ? 'pre-write' : 'post-write and Stop'}). A fresh host event is required to prove activation.`;
      }
      if (host === 'agent-plugin' && !protectedContext.tokens.has(section) && !section.startsWith('RESOLVED_CONTEXT:') && !section.startsWith('CONTEXT_STALE:')) return portableInstruction(section);
      return section;
    }).filter((section) => section !== '');
    if (host === 'agent-plugin' && !hadSubagentDirective) projectedSections.push(inlineDirective);
    stdout = projectedSections.join('\n\n---\n\n');
    stdout = protectedContext.restore(stdout);
    stdout += `\nPLUGIN_HOOK_STATE: ${host}: ${host === 'agent-plugin' || host === 'opencode' ? 'unavailable' : activation.state}. This describes plugin configuration, not fresh host activation evidence.\n`;
    return stdout;
  }
  if (command === 'doctor') {
    const report = JSON.parse(stdout);
    if (!Array.isArray(report.findings)) throw new Error('Unknown engine doctor report format.');
    const root = resolvedProject(report);
    report.pluginHook = { host, ...readHookActivation(root), evidence: 'configuration-only' };
    if (host === 'agent-plugin' || host === 'opencode') report.pluginHook = { host, state: 'unavailable', enabled: false };
    report.findings = projectFindings(report.findings, host, { compact: false });
    report.findings.push(...detectProjectConflicts(root, { host }));
    report.migrationPolicy = 'Report proposed migrations; obtain explicit user authorization before editing project context. Plugin doctor never applies migrations.';
    stdout = `${JSON.stringify(report, null, 2)}\n`;
  }
  if (host === 'agent-plugin' && /^live(?:-|$)/.test(command)) {
    const chunks = [];
    const output = createEngineOutputStream({ command, host, cwd, write: chunk => chunks.push(chunk) });
    output.push(stdout);
    output.finish();
    return chunks.join('');
  }
  return stdout;
}
