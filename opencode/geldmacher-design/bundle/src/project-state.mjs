import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { hostInvocation, resolveHost } from './host.mjs';
import { loadModules } from './registry.mjs';
import { readHookActivation, planHookActivation, applyHookActivation } from './hook-config.mjs';
export { readHookActivation } from './hook-config.mjs';

const DEFAULT_PLUGIN_ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const IMPECCABLE_MARKERS = [
  'skills/impeccable/scripts/impeccable',
  'skills/impeccable/scripts/hook-before-edit.mjs',
  'skills/impeccable/scripts/hook.mjs',
];

function safeJson(filePath) {
  if (!fs.existsSync(filePath)) return { exists: false, malformed: false, value: null };
  try {
    return { exists: true, malformed: false, value: JSON.parse(fs.readFileSync(filePath, 'utf8')) };
  } catch (error) {
    return { exists: true, malformed: true, value: null, error: error.message };
  }
}

function valueContainsMarker(value) {
  if (typeof value === 'string') return IMPECCABLE_MARKERS.some((marker) => value.includes(marker));
  if (Array.isArray(value)) return value.some(valueContainsMarker);
  if (value && typeof value === 'object') return Object.values(value).some(valueContainsMarker);
  return false;
}

function repositoryRoot(projectRoot) {
  let current = path.resolve(projectRoot);
  while (true) {
    if (fs.existsSync(path.join(current, '.git'))) return current;
    const parent = path.dirname(current);
    if (parent === current) return path.resolve(projectRoot);
    current = parent;
  }
}

function codexSkillCandidates(projectRoot) {
  const root = path.resolve(projectRoot);
  const repoRoot = repositoryRoot(root);
  const candidates = [];
  let current = root;
  while (true) {
    candidates.push(path.join(current, '.agents', 'skills', 'impeccable'));
    if (current === repoRoot) break;
    current = path.dirname(current);
  }
  return candidates;
}

export function detectProjectConflicts(projectRoot, options = {}) {
  const host = resolveHost(options.host, options.env);
  if (host === 'agent-plugin' || host === 'opencode') return [];
  const root = path.resolve(projectRoot);
  const conflicts = [];
  const directSkills = host === 'cursor'
    ? [path.join(root, '.cursor', 'skills', 'impeccable')]
    : codexSkillCandidates(root);
  for (const directSkill of directSkills.filter((candidate) => fs.existsSync(candidate))) {
    conflicts.push({
      id: 'direct-impeccable-installation',
      severity: 'conflict',
      host,
      path: path.relative(root, directSkill),
      message: host === 'cursor'
        ? 'A project-local Impeccable skill under .cursor/skills can shadow the Grok Build plugin copy.'
        : 'A repository Codex Impeccable skill duplicates the plugin skill name.',
    });
  }

  const hooksPath = path.join(root, host === 'cursor' ? '.cursor' : '.codex', 'hooks.json');
  const hooks = safeJson(hooksPath);
  if (hooks.malformed) {
    conflicts.push({
      id: `malformed-${host}-hooks`,
      severity: 'diagnostic',
      host,
      path: path.relative(root, hooksPath),
      message: `The project ${host === 'cursor' ? 'Grok Build (.cursor/hooks.json)' : 'Codex'} hook manifest is malformed; it was not changed.`,
    });
  } else if (hooks.value?.hooks && valueContainsMarker(hooks.value.hooks)) {
    conflicts.push({
      id: 'duplicate-impeccable-hook',
      severity: 'conflict',
      host,
      path: path.relative(root, hooksPath),
      message: 'A project-local Impeccable hook would run beside the plugin hook.',
    });
  }
  return conflicts;
}

export function projectRootFromEvent(event, fallback = process.cwd()) {
  const candidates = [
    event?.workspace_root,
    event?.project_root,
    event?.cwd,
    event?.tool_input?.cwd,
    fallback,
  ];
  const selected = candidates.find((candidate) => typeof candidate === 'string' && candidate.trim());
  return path.resolve(selected || fallback);
}

export function inspectProject(projectRoot = process.cwd(), options = {}) {
  const pluginRoot = path.resolve(options.pluginRoot || DEFAULT_PLUGIN_ROOT);
  const requestedRoot = path.resolve(projectRoot);
  const host = resolveHost(options.host, options.env);
  let diagnosis = { status: 'not-checked' };
  if (options.contextReader) {
    try { diagnosis = options.contextReader({ projectRoot: requestedRoot, pluginRoot, host, target: options.target, env: options.env }); }
    catch (error) { diagnosis = { status: 'unavailable', error: error.message }; }
  }
  const root = diagnosis.status === 'available' ? diagnosis.projectRoot : requestedRoot;
  const manifestPath = host === 'cursor'
    ? path.join(pluginRoot, '.cursor-plugin', 'plugin.json')
    : host === 'codex'
      ? path.join(pluginRoot, '.codex-plugin', 'plugin.json')
      : host === 'opencode'
        ? path.join(pluginRoot, '.opencode-plugin', 'plugin.json')
        : path.join(pluginRoot, 'plugin.json');
  const manifest = JSON.parse(fs.readFileSync(manifestPath, 'utf8'));
  const modules = loadModules(pluginRoot);
  const skillText = fs.readFileSync(path.join(pluginRoot, 'skills', 'impeccable', 'SKILL.md'), 'utf8');
  const skillVersion = skillText.match(/^\s+version:\s*["']?([^\s"']+)["']?\s*$/m)?.[1]
    || skillText.match(/^version:\s*([^\s]+)\s*$/m)?.[1]
    || null;
  const impeccableModule = modules.find((module) => module.id === 'impeccable');
  const configuration = readHookActivation(root);
  const activation = host === 'agent-plugin' || host === 'opencode'
    ? { state: 'unavailable', enabled: false, explicit: false, path: null }
    : configuration;
  const hook = {
    ...activation,
    mode: host === 'cursor' ? 'pre-write' : host === 'codex' ? 'post-write-stop' : 'none',
  };
  const conflicts = detectProjectConflicts(root, { host });
  const context = {
    product: diagnosis.status === 'available' ? diagnosis.context.product.state === 'present' : fs.existsSync(path.join(root, 'PRODUCT.md')),
    design: diagnosis.status === 'available' ? diagnosis.context.design.state === 'present' : fs.existsSync(path.join(root, 'DESIGN.md')),
    impeccableDirectory: fs.existsSync(path.join(root, '.impeccable')),
  };
  const state = {
    host,
    projectRoot: root,
    plugin: { name: manifest.name, version: manifest.version },
    upstream: {
      name: 'Impeccable',
      version: impeccableModule?.version || null,
      skillVersion,
      tag: impeccableModule?.source?.tag || null,
      commit: impeccableModule?.source?.commit || null,
      archiveSha256: impeccableModule?.source?.archiveSha256 || null,
    },
    modules: modules.map((module) => ({ id: module.id, version: module.version, license: module.license })),
    motion: {
      version: modules.find(module => module.id === 'motion')?.version || null,
      commit: modules.find(module => module.id === 'motion')?.source?.commit || null,
      mcp: readMotionConfiguration(pluginRoot, host, manifest),
    },
    hook,
    conflicts,
    context,
  };
  state.readiness = assessReadiness(state, diagnosis, configuration, options);
  return state;
}

function readMotionConfiguration(pluginRoot, host, manifest) {
  const result = { configuration: 'not-bundled', endpoint: null, availability: 'not-checked' };
  if (host === 'agent-plugin') return result;
  if (manifest.mcpServers !== './mcp.json') return { ...result, configuration: 'invalid' };
  const file = path.join(pluginRoot, 'mcp.json');
  if (!fs.existsSync(file)) return { ...result, configuration: 'missing' };
  try {
    const config = JSON.parse(fs.readFileSync(file, 'utf8'));
    if (JSON.stringify(config) !== JSON.stringify({ mcpServers: { motion: { url: 'https://mcp.motion.dev' } } })) return { ...result, configuration: 'invalid' };
    return { ...result, configuration: 'bundled', endpoint: 'https://mcp.motion.dev' };
  } catch { return { ...result, configuration: 'invalid' }; }
}

function assessReadiness(state, diagnosis, configuration, options) {
  const findings = [...state.conflicts];
  if (state.host === 'agent-plugin') {
    findings.push({
      id: 'hook-unavailable',
      severity: 'diagnostic',
      message: 'Agent Plugins v1 does not standardize plugin hooks; design checks remain unavailable in this target.',
    });
  }
  const tagVersion = state.upstream.tag?.replace(/^skill-v/, '');
  if (new Set([state.upstream.version, state.upstream.skillVersion, tagVersion]).size !== 1) {
    findings.push({
      id: 'upstream-version-drift',
      severity: 'diagnostic',
      message: `Impeccable module=${state.upstream.version}, skill=${state.upstream.skillVersion}, tag=${state.upstream.tag}.`,
    });
  }
  if (configuration.state === 'malformed') {
    findings.push({
      id: 'malformed-impeccable-config',
      severity: 'diagnostic',
      path: path.relative(state.projectRoot, configuration.path),
      message: `Configuration is malformed and therefore treated as disabled: ${configuration.error}`,
    });
  }
  const nodeMajor = Number.parseInt(options.nodeVersion || process.versions?.node || '0', 10);
  if (nodeMajor < 22) {
    findings.push({ id: 'node-baseline', severity: 'diagnostic', message: `Node ${nodeMajor} is below the supported baseline 22.` });
  }
  const context = diagnosis.context || Object.fromEntries(['product', 'design'].map(name => [name, { state: 'unverified', path: null, inherited: false }]));
  const actions = [];
  if (diagnosis.status !== 'available') findings.push({ id: 'context-diagnosis-unavailable', severity: 'diagnostic', message: diagnosis.error || 'Context inheritance and maintenance have not been checked.' });
  const registryUnverified = diagnosis.status === 'available' && diagnosis.ruleRegistryAvailable !== true;
  if (registryUnverified) findings.push({
    id: 'rule-registry-unverified', severity: 'diagnostic', source: 'impeccable',
    message: diagnosis.ruleRegistryAvailable === false
      ? 'The rule registry is unavailable; ignored rule IDs could not be validated. Other resolved context remains available.'
      : 'The doctor report does not establish rule registry availability; ignored rule ID validation is unverified. Other resolved context remains available.',
  });
  const designEntry = hostInvocation(state.host, 'design');
  for (const [name, operation] of [['product', 'init'], ['design', 'document']]) {
    if (context[name].state !== 'missing' || diagnosis.selectionRequired) continue;
    findings.push({ id: `${name}-context-missing`, severity: 'advisory', message: `${name === 'product' ? 'PRODUCT.md' : 'DESIGN.md'} is not captured for this project. Continue using the available request and incumbent interface.` });
    actions.push({
      operation,
      requiresConfirmation: true,
      reason: name === 'product'
        ? `Offer ${designEntry} init separately from status and diagnose. It records product knowledge. Status and diagnose do not create PRODUCT.md.`
        : `Offer ${designEntry} document separately only when an incumbent interface should be captured. Skip it when the project has no interface yet. Status and diagnose do not create DESIGN.md.`,
    });
  }
  for (const finding of diagnosis.findings || []) {
    if (findings.some(item => item.id === finding.id && item.path === finding.path)) continue;
    findings.push({ ...finding, source: 'impeccable', message: finding.summary ?? finding.message });
    if (finding.fix) actions.push({ findingId: finding.id, requiresConfirmation: true, reason: finding.fix });
  }
  if (diagnosis.selectionRequired) findings.push({ id: 'project-selection-required', severity: 'advisory', message: 'Choose the requested app or explicitly target the repository root before interpreting app readiness or applying setup.' });
  const configFiles = ['config.json', 'config.local.json'].filter(name => fs.existsSync(path.join(state.projectRoot, '.impeccable', name)));
  return {
    state: diagnosis.status !== 'available' || registryUnverified || configuration.state === 'malformed' ? 'unverified'
      : findings.some(finding => finding.id !== 'hook-unavailable') ? 'attention' : 'ready',
    continueWork: true,
    scope: { state: diagnosis.selectionRequired ? 'selection-required' : diagnosis.status === 'available' ? 'resolved' : 'unverified',
      projectRoot: state.projectRoot, repoRoot: diagnosis.repoRoot || null, candidates: diagnosis.candidates || [] },
    context,
    configuration: { state: configuration.state === 'malformed' ? 'malformed' : configFiles.length ? 'present' : 'absent', files: configFiles },
    findings, actions,
    policy: 'Report actionable changes once per task and continue permitted UI work. No setup, context writes, migrations or hook activation without a separate confirmed preview. Configuration is not fresh host activation evidence.',
  };
}

export function diagnoseProject(projectRoot = process.cwd(), options = {}) {
  const state = inspectProject(projectRoot, options);
  return { ...state, findings: state.readiness.findings };
}

export function setupProject(projectRoot = process.cwd(), options = {}) {
  const state = inspectProject(projectRoot, options);
  const unresolved = options.contextReader && state.readiness.scope.state !== 'resolved';
  const malformed = state.readiness.configuration.state === 'malformed';
  const enableHook = state.host !== 'agent-plugin' && state.host !== 'opencode' && options.enableHook !== false;
  const plan = {
    writes: enableHook && !malformed && !unresolved
      ? planHookActivation(state.projectRoot, true).map(({ name }) => `.impeccable/${name}: set hook.enabled=true`) : [],
    offers: [
      state.context.product
        ? 'PRODUCT.md already exists. This check preview does not update it.'
        : `This check preview only writes check configuration. It does not create PRODUCT.md, because that file records product knowledge this command does not have. Offer ${hostInvocation(state.host, 'design')} init as a separate confirmed step; do not run it from this preview.`,
      state.context.design
        ? 'DESIGN.md already exists. This check preview does not update it.'
        : `This check preview does not create DESIGN.md. That file records an interface already present in the project. Offer ${hostInvocation(state.host, 'design')} document only when an incumbent design should be captured, and skip it when there is no interface yet. Do not run it from this preview.`,
    ],
  };

  if (!options.apply) return { applied: false, state, plan };
  if (unresolved) return { applied: false, blocked: true, state, plan, reason: 'Resolve the project scope before applying setup. UI work may continue with available evidence.' };
  if (state.conflicts.some((finding) => finding.severity === 'conflict')) {
    return { applied: false, blocked: true, state, plan, reason: 'Resolve or explicitly retain the shadowing/double-hook conflict before activation.' };
  }
  if (malformed) {
    return { applied: false, blocked: true, state, plan, reason: 'Malformed config is never overwritten by setup.' };
  }
  const written = enableHook ? applyHookActivation(state.projectRoot, true) : [];
  return { applied: true, state: inspectProject(projectRoot, options), plan, written };
}

export function setProjectHook(projectRoot, enabled, options = {}) {
  const state = inspectProject(projectRoot, options);
  if (state.host === 'agent-plugin') {
    throw new Error('Hook management is unavailable because Agent Plugins v1 does not standardize plugin hooks.');
  }
  if (state.host === 'opencode') {
    throw new Error('Hook management is unavailable because the OpenCode 2.1.2 package does not include a hook adapter.');
  }
  if (state.hook.state === 'malformed') throw new Error('Malformed config requires a deliberate manual repair.');
  if (enabled && state.conflicts.some((finding) => finding.severity === 'conflict')) {
    throw new Error('Activation refused because a direct Impeccable installation or duplicate hook exists.');
  }
  applyHookActivation(state.projectRoot, enabled);
  return '.impeccable/config.json';
}
