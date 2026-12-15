import { createHash } from "node:crypto";
import { createRequire } from "node:module";
import { lstatSync, readFileSync, realpathSync } from "node:fs";
import { dirname, isAbsolute, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const references = join(here, "..", "references");
const require = createRequire(import.meta.url);
const { validateDocument } = require(join(references, "validate-findings.cjs"));
const coverage = require(join(references, "validate-coverage-ledger.cjs"));
const schema = require(join(references, "report-schema.json"));

const abusePattern = /^Abuse path: \S.*$/m;
const reachabilityPattern = /^Reachability: (reachable|not_reachable|insufficient) — \S.*$/m;
const expectedReachability = {
  confirmed: "reachable",
  rejected: "not_reachable",
  needs_validation: "insufficient",
};
const maxBytes = 5 * 1024 * 1024;

export function validateReport(findings, reportSchema = schema) {
  const errors = [...validateDocument(findings, reportSchema)];
  if (errors.length > 0 || !Array.isArray(findings)) return errors;
  findings.forEach((finding, index) => {
    const description = typeof finding?.description === "string" ? finding.description : "";
    if (!abusePattern.test(description)) {
      errors.push(`#${index}: description must contain "Abuse path: " followed by how the issue is abused`);
    }
    const match = description.match(reachabilityPattern);
    if ((description.match(/^Reachability:/gm)?.length ?? 0) > 1) {
      errors.push(`#${index}: description must contain exactly one Reachability line`);
    } else if (!match) {
      errors.push(`#${index}: description must contain "Reachability: reachable|not_reachable|insufficient — " and the reason`);
    } else if (expectedReachability[finding.verdict] && match[1] !== expectedReachability[finding.verdict]) {
      errors.push(`#${index}: verdict ${finding.verdict} requires Reachability: ${expectedReachability[finding.verdict]} (do not round needs_validation up to confirmed); got ${match[1]}`);
    }
  });
  return errors;
}

export function validateReportFile(file) {
  const path = resolve(file);
  let stat;
  try {
    stat = lstatSync(path);
  } catch (error) {
    process.stderr.write(`findings file is not readable: ${error.message}\n`);
    return 1;
  }
  if (stat.isSymbolicLink() || !stat.isFile()) {
    process.stderr.write("findings file must be a regular file\n");
    return 1;
  }
  if (stat.size > maxBytes) {
    process.stderr.write("findings file exceeds 5 MiB\n");
    return 1;
  }
  let findings;
  try {
    findings = JSON.parse(readFileSync(path, "utf8"));
  } catch (error) {
    process.stderr.write(`findings file is not JSON: ${error.message}\n`);
    return 1;
  }
  const errors = validateReport(findings);
  if (errors.length > 0) {
    for (const error of errors) process.stderr.write(`ERROR: ${error}\n`);
    process.stderr.write(`FAIL: ${errors.length} validation error(s)\n`);
    return 1;
  }
  process.stdout.write(`PASS: ${findings.length} findings valid\n`);
  return 0;
}

// Both phases are read-only. Hash exactly the inputs that passed validation.
function readArtifact(directory, name) {
  try {
    return coverage.readFileWithinLimit(join(directory, name));
  } catch (error) {
    if (error.code === "ENOENT") throw new Error(`${name} is missing`);
    throw new Error(`${name} could not be opened safely (regular UTF-8 file, at most 5 MiB, no symlinks)`);
  }
}

function readJson(directory, name, hash) {
  const text = readArtifact(directory, name);
  try {
    coverage.preflightJsonText(text);
    const value = JSON.parse(text);
    // A literal NUL cannot occur in valid JSON, so file boundaries are unambiguous.
    hash.update("\0").update(text);
    return value;
  } catch {
    throw new Error(`${name} is invalid JSON or exceeds structural limits`);
  }
}

const hasText = value => typeof value === "string" && coverage.hasVisibleProse(value);
const textList = value => Array.isArray(value) && value.every(hasText);

function checkMetadata(metadata, level) {
  function requireField(field, valid) {
    if (!valid) throw new Error(`run-metadata.json has missing or invalid ${field}`);
  }
  requireField("run_id", hasText(metadata?.run_id));
  if (metadata.incomplete_reason != null && metadata.incomplete_reason !== "") {
    throw new Error("run-metadata.json has an incomplete_reason");
  }
  if ((level === "audit" || metadata.run_status !== undefined) && metadata.run_status !== "complete") {
    throw new Error("run-metadata.json requires run_status complete");
  }
  if (level === "review") return;

  requireField("repo", hasText(metadata.repo));
  requireField("target", hasText(metadata.target) && isAbsolute(metadata.target));
  requireField("source_ref", hasText(metadata.source_ref));
  requireField("profile", ["quick", "standard", "deep"].includes(metadata.profile));
  requireField("scope_paths", textList(metadata.scope_paths) && metadata.scope_paths.length > 0);
  // Reserve four reconnaissance calls, one or two critics and one verifier.
  const minimum = metadata.profile === "quick" ? 6 : 7;
  requireField("budget", metadata.budget === null ||
    (Number.isSafeInteger(metadata.budget) && metadata.budget >= minimum));
  requireField("execution_policy", metadata.execution_policy === "sandboxed-source-and-local-only");
  requireField("selected_companion_files", textList(metadata.selected_companion_files));
  requireField("prior_run_paths", textList(metadata.prior_run_paths));
  const owners = metadata.shared_file_owners;
  requireField("shared_file_owners", owners && typeof owners === "object" && !Array.isArray(owners) &&
    Object.keys(owners).length > 0 && Object.entries(owners).every(([file, owner]) => hasText(file) && hasText(owner)));
}

function checkAudit(directory, findings, hash) {
  const units = readJson(directory, "coverage-ledger.json", hash);
  const errors = coverage.validateDocument(units);
  if (errors.length) throw new Error(`coverage-ledger.json failed validation: ${errors[0]}`);

  // A candidate stays in the ledger after adjudication. Only live links count.
  const candidates = new Set();
  for (const unit of units) {
    if (unit.status === "planned" || unit.status === "in_progress") {
      throw new Error("coverage-ledger.json has unfinished units");
    }
    if (unit.status !== "candidate") continue;
    if (unit.unresolved.length) throw new Error("coverage-ledger.json has unresolved candidates");
    for (const fingerprint of unit.result_fingerprints) candidates.add(fingerprint);
  }
  if (!units.some(unit => unit.reviewed_paths.length > 0)) {
    throw new Error("coverage-ledger.json has no reviewed paths");
  }
  if (findings.length !== candidates.size || findings.some(({ fingerprint }) => !candidates.has(fingerprint))) {
    throw new Error("ledger candidates and final findings must have the same fingerprints");
  }
}

function checkSummary(directory, marker) {
  const summary = readArtifact(directory, "security-summary.md").trimEnd();
  const start = summary.lastIndexOf("\n") + 1;
  const body = summary.slice(0, start);
  if (summary.slice(start) !== marker || body.includes("<!-- geldmacher-security:")) {
    throw new Error("missing, duplicate or stale summary marker (rerun --prepare and regenerate the summary)");
  }
  if (!coverage.hasVisibleProse(body.replace(/<!--[\s\S]*?(?:-->|$)/g, ""))) {
    throw new Error("security-summary.md needs a readable summary before the marker");
  }
}

function checkRun(phase, level, directory) {
  const hash = createHash("sha256").update(level);
  const findings = readJson(directory, "findings.json", hash);
  const errors = validateReport(findings);
  if (errors.length) throw new Error(`findings.json failed validation: ${errors[0]}`);
  checkMetadata(readJson(directory, "run-metadata.json", hash), level);
  if (level === "audit") checkAudit(directory, findings, hash);
  const marker = `<!-- geldmacher-security:${level}:sha256:${hash.digest("hex")} -->`;
  if (phase === "--prepare") {
    process.stdout.write(`${marker}\n`);
    return;
  }
  checkSummary(directory, marker);
  process.stdout.write(`PASS: ${level} report inputs match the summary marker (${findings.length} findings)\n`);
}

export function runReportCli(moduleUrl, usagePath) {
  const entrypoint = process.argv[1];
  if (!entrypoint) return;
  const modulePath = fileURLToPath(moduleUrl);
  if (resolve(entrypoint) !== modulePath) {
    try {
      if (realpathSync(entrypoint) !== modulePath) return;
    } catch {
      return;
    }
  }
  const args = process.argv.slice(2);
  const [phase, level, directory] = args;
  if (args.length === 1 && phase && !phase.startsWith("--")) {
    process.exitCode = validateReportFile(phase);
    return;
  }
  if (args.length !== 3 || !["--prepare", "--final"].includes(phase) ||
      !["review", "audit"].includes(level) || !directory) {
    process.stderr.write(`Usage: node ${usagePath} <findings.json>\n` +
      `       node ${usagePath} <--prepare|--final> <review|audit> <reportDir>\n`);
    process.exitCode = 1;
    return;
  }
  try {
    checkRun(phase, level, resolve(directory));
  } catch (error) {
    process.stderr.write(`INCOMPLETE: ${error.message}\n`);
    process.exitCode = 1;
  }
}

runReportCli(import.meta.url, "skills/security/scripts/validate-report.mjs");
