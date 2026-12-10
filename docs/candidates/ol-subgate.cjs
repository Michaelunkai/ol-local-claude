'use strict';
// ol-subgate: pure helpers that make '/sub N <mission>' deterministic in ool (local model).
// Dependency-free CommonJS. Exports: parseSub, subLaw, askRule, subAction, doneNudge.
// Designed as a sibling of ol-appgate.cjs; wire with the same pattern (see integration diff).

const GATE_PREFIX = '[subgate]';
const MAX_NUDGES = 2;
const MISSION_CAP = 300;
const AGENT_TOOLS = new Set(['Agent', 'Task']);

// ---------------------------------------------------------------- parseSub
// Accepts '/sub 4 build X', '/sub build X' (N missing), '/sub 4' (mission missing),
// and the expanded slash-command form '<command-name>/sub</command-name> ... <command-args>4 build X</command-args>'.
function textOf(content) {
  if (typeof content === 'string') return content;
  if (!Array.isArray(content)) return '';
  return content.filter((b) => b && b.type === 'text').map((b) => b.text || '').join('\n');
}

function parseSub(text) {
  if (typeof text !== 'string') return { active: false };
  const t = text.trim();
  if (!t) return { active: false };
  const tagged = t.match(/<command-name>\s*\/?sub\s*<\/command-name>[\s\S]*?<command-args>([\s\S]*?)<\/command-args>/i);
  let rest = null;
  if (tagged) rest = tagged[1].trim();
  else {
    const m = t.match(/(^|\s)\/sub(?=\s|$)\s*([\s\S]*)$/);
    if (m) rest = m[2].trim();
  }
  if (rest === null) return { active: false };
  const nm = rest.match(/^(\d{1,2})(?=\s|$)\s*([\s\S]*)$/);
  const n0 = nm ? parseInt(nm[1], 10) : null;
  const n = n0 && n0 >= 1 && n0 <= 20 ? n0 : null;
  const mission = (n ? nm[2] : rest).replace(/\s+/g, ' ').trim();
  return {
    active: true,
    n,
    mission: mission.length ? mission : null,
  };
}

// ---------------------------------------------------------------- system rules
function askRule(p) {
  const missing = !p.n && !p.mission ? 'the agent count N and the mission' : !p.n ? 'the agent count N (a number 1-20)' : 'the mission (what the team must do)';
  return (
    `SUB RULE: the user invoked /sub but ${missing} is missing. ` +
    `Do NOT call any tool and do NOT start work. Reply with ONE short plain-text question asking only for ${missing}. Nothing else.`
  );
}

function subLaw(p) {
  const mission = String(p.mission || '').slice(0, MISSION_CAP);
  const law =
    `SUB LAW: N=${p.n}. Mission: "${mission}"\n` +
    `Dispatch exactly ${p.n} Agent tool calls in ONE assistant message, each with a distinct, self-contained prompt slice ` +
    `(its own scope, files, and deliverable; no overlap), subagent_type general-purpose. ` +
    `Do not dispatch fewer or more than ${p.n}. Then wait for the results, integrate them, and report. ` +
    `Do not do the specialist work yourself.`;
  return law.length <= 900 ? law : law.slice(0, 897) + '...';
}

// Returns {kind:'law'|'ask', text} or null when /sub is not in the latest user text.
function subAction(messages) {
  if (!Array.isArray(messages)) return null;
  const lastUser = [...messages].reverse().find(isTextUser);
  if (!lastUser) return null;
  const p = parseSub(textOf(lastUser.content));
  if (!p.active) return null;
  if (!p.n || !p.mission) return { kind: 'ask', text: askRule(p), parsed: p };
  return { kind: 'law', text: subLaw(p), parsed: p };
}

// ---------------------------------------------------------------- doneNudge
function isGateMsg(m) {
  return m && m.role === 'user' && textOf(m.content).trimStart().startsWith(GATE_PREFIX);
}

// a real user prompt: role user, not a gate nudge, and has text (tool_result-only turns are skipped)
function isTextUser(m) {
  return !!m && m.role === 'user' && !isGateMsg(m) && textOf(m.content).trim().length > 0;
}

function agentCount(blocks) {
  return blocks.filter((b) => b && b.type === 'tool_use' && AGENT_TOOLS.has(b.name)).length;
}

// messages: conversation including the candidate assistant turn as last element.
// Returns a re-ask string or null.
function doneNudge(messages) {
  if (!Array.isArray(messages) || !messages.length) return null;
  let uIdx = -1;
  for (let i = messages.length - 1; i >= 0; i--) {
    const m = messages[i];
    if (isTextUser(m)) { uIdx = i; break; }
  }
  if (uIdx < 0) return null;
  const p = parseSub(textOf(messages[uIdx].content));
  if (!p.active || !p.n || !p.mission) return null;

  const nudges = messages.filter(isGateMsg).length;
  if (nudges >= MAX_NUDGES) return null;

  const last = messages[messages.length - 1];
  if (!last || last.role !== 'assistant') return null;
  const blocks = Array.isArray(last.content) ? last.content : [];
  const count = agentCount(blocks);
  const hasTool = blocks.some((b) => b && b.type === 'tool_use');

  // dispatched earlier in this turn? (any assistant Agent call after the user text)
  let dispatchedBefore = false;
  for (let i = uIdx + 1; i < messages.length - 1; i++) {
    const m = messages[i];
    if (m && m.role === 'assistant' && Array.isArray(m.content) && agentCount(m.content) > 0) { dispatchedBefore = true; break; }
  }

  if (count === p.n) return null;
  if (count > 0) {
    return (
      `${GATE_PREFIX} You sent ${count} Agent tool calls. The SUB LAW requires EXACTLY ${p.n}. ` +
      `Re-send ONE assistant message with exactly ${p.n} Agent tool calls, each with a distinct self-contained slice.`
    );
  }
  if (hasTool) return null; // non-Agent tool work (e.g. a read) is allowed before dispatch
  if (dispatchedBefore) return null; // already dispatched; a final report with no tool is fine
  return (
    `${GATE_PREFIX} No Agent tool call yet. Dispatch EXACTLY ${p.n} Agent tool calls in ONE assistant message ` +
    `(distinct slices, subagent_type general-purpose). Do not answer alone.`
  );
}

module.exports = { parseSub, subLaw, askRule, subAction, doneNudge };
