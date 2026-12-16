import { spawnSync } from "node:child_process";
import { randomBytes } from "node:crypto";
import { mkdirSync, realpathSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { createInterface } from "node:readline";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const references = join(here, "..", "references");
const allowedScripts = new Map([
  ["deps/scan-deps.cjs", join(references, "deps", "scan-deps.cjs")],
  ["delegate/run-agents.cjs", join(references, "delegate", "run-agents.cjs")],
]);
const defaultStep = {
  "deps/scan-deps.cjs": "dependency-check",
  "delegate/run-agents.cjs": "agent-processes",
};

export function isYesFlag(arg) {
  return arg === "--yes" || arg.startsWith("--yes=");
}

export function assessConfirmation({ isTTY, line, nonce, args }) {
  if (args.some(isYesFlag)) {
    return { action: "reject", code: 2, reason: "Do not pass `--yes`. A flag is not user approval." };
  }
  if (!isTTY) {
    return {
      action: "gap",
      code: 3,
      reason: "The shell is not a terminal, so this step was not run.",
    };
  }
  const typed = String(line ?? "").trim();
  if (typed === `approve ${nonce}`) return { action: "run", code: 0, reason: "" };
  if (typed === "decline" || typed === "") {
    return { action: "gap", code: 4, reason: "The user declined this step." };
  }
  return { action: "gap", code: 4, reason: "The confirmation phrase did not match." };
}

export function writeCoverageGap(out, step, reason) {
  const directory = resolve(out);
  const record = {
    step,
    declined: true,
    network: false,
    spawn: false,
    coverage: "gap",
    reason,
  };
  mkdirSync(directory, { recursive: true });
  const file = join(directory, "coverage-gap.json");
  writeFileSync(file, `${JSON.stringify(record, null, 2)}\n`);
  writeFileSync(join(directory, "coverage-gap.md"), `Coverage gap: ${step} did not run. ${reason}\n`);
  return file;
}

function fail(message, code) {
  process.stderr.write(`audit-step: ${message}\n`);
  return code;
}

function resolveScript(name) {
  const expected = allowedScripts.get(name);
  if (!expected) return null;
  try {
    const resolved = realpathSync(expected);
    const viaName = realpathSync(join(references, ...name.split("/")));
    if (resolved !== viaName) return null;
    return resolved;
  } catch {
    return null;
  }
}

function parseInvocation(argv) {
  const command = argv[0];
  if (command !== "plan" && command !== "confirm" && command !== "decline") {
    return { error: "usage: audit-step.mjs plan|confirm|decline [options] -- <script> [args]" };
  }
  const rest = argv.slice(1);
  let out;
  let step;
  let reason;
  let index = 0;
  while (index < rest.length && rest[index] !== "--") {
    const option = rest[index];
    if (option === "--out") {
      out = rest[index + 1];
      if (!out) return { error: "--out needs a directory" };
      index += 2;
      continue;
    }
    if (option === "--step") {
      step = rest[index + 1];
      if (!step) return { error: "--step needs a name" };
      index += 2;
      continue;
    }
    if (option === "--reason") {
      reason = rest[index + 1];
      if (!reason) return { error: "--reason needs text" };
      index += 2;
      continue;
    }
    return { error: `unknown option ${option}` };
  }
  if (command === "decline") {
    if (!out || !step) return { error: "decline needs --out and --step" };
    return { command, out, step, reason: reason ?? "The user declined this step.", script: null, args: [] };
  }
  if (rest[index] !== "--") return { error: "missing -- before the vendored script" };
  const scriptArgs = rest.slice(index + 1);
  const scriptName = scriptArgs[0];
  const script = resolveScript(scriptName);
  if (!script) return { error: "script must be deps/scan-deps.cjs or delegate/run-agents.cjs" };
  return {
    command,
    out,
    step: step ?? defaultStep[scriptName],
    reason,
    script,
    scriptName,
    args: scriptArgs.slice(1),
  };
}

function runVendored(script, args, addYes) {
  const finalArgs = addYes ? [...args, "--yes"] : args;
  const child = spawnSync(process.execPath, [script, ...finalArgs], { stdio: "inherit" });
  return child.status === null ? 1 : child.status;
}

function readLine() {
  return new Promise((resolveLine) => {
    let settled = false;
    const input = createInterface({ input: process.stdin, crlfDelay: Infinity });
    const finish = (line) => {
      if (settled) return;
      settled = true;
      input.close();
      resolveLine(String(line ?? "").replaceAll("\r", ""));
    };
    input.once("line", finish);
    input.once("close", () => finish(""));
  });
}

async function confirm(parsed) {
  if (parsed.args.some(isYesFlag)) return fail("Do not pass `--yes`. A flag is not user approval.", 2);
  const nonce = randomBytes(8).toString("hex");
  if (!process.stdin.isTTY) {
    const reason = assessConfirmation({ isTTY: false, line: "", nonce, args: parsed.args }).reason;
    process.stderr.write(`audit-step: ${reason}\n`);
    if (!parsed.out) return fail("pass --out to record the coverage gap", 3);
    const file = writeCoverageGap(parsed.out, parsed.step, reason);
    process.stdout.write(`audit-step: wrote ${file}\n`);
    return 3;
  }
  process.stdout.write(`audit-step: confirm ${parsed.scriptName} by typing approve ${nonce}\nType decline to skip this step.\n`);
  const line = await readLine();
  const decision = assessConfirmation({ isTTY: true, line, nonce, args: parsed.args });
  if (decision.action === "run") {
    process.stderr.write("audit-step: user confirmed on this terminal. Running the step.\n");
    return runVendored(parsed.script, parsed.args, true);
  }
  if (!parsed.out) return fail(`${decision.reason} Pass --out to record the coverage gap.`, decision.code);
  const file = writeCoverageGap(parsed.out, parsed.step, decision.reason);
  process.stdout.write(`audit-step: wrote ${file}\n`);
  return decision.code;
}

export async function runAuditStep(argv, io = process) {
  const parsed = parseInvocation(argv);
  if (parsed.error) return fail(parsed.error, 2);
  if (parsed.command === "decline") {
    const file = writeCoverageGap(parsed.out, parsed.step, parsed.reason);
    io.stdout.write(`audit-step: wrote ${file}\n`);
    return 0;
  }
  if (parsed.args.some(isYesFlag)) return fail("Do not pass `--yes`. A flag is not user approval.", 2);
  if (parsed.command === "plan") {
    io.stderr.write("audit-step: plan only. Do not pass `--yes`. A shell that is not a terminal cannot confirm.\n");
    return runVendored(parsed.script, parsed.args, false);
  }
  return confirm(parsed);
}

function isDirectRun() {
  const entry = process.argv[1];
  if (!entry) return false;
  try {
    return realpathSync(entry) === realpathSync(fileURLToPath(import.meta.url));
  } catch {
    return false;
  }
}

if (isDirectRun()) {
  runAuditStep(process.argv.slice(2)).then((code) => {
    process.exitCode = code;
  });
}
