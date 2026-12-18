// MICRO-PT59 · the other end of the port: what EMStudio does with the ops
// EM Tools sent over the Sidecar.
//
//   node tests/pt59_apply_on_emstudio.mjs <capture.json> [<EMStudio dir>]
//
// Called by tests/blender_smoke_pt59_stamped_removals.py. EMStudio is only
// READ: its own `hub.opsForLocalChange` and `crdt.applyOp` (the two steps of
// `main.ts::applyWireOp` → `DocumentStore.applyCrdtOp`), bundled with the
// esbuild of its node_modules, as `frontend/scripts/check-delete-wire.mjs`
// does. The capture holds `before` (the em.json section as the two ends had
// it), `payloads` (the bodies of the `op` envelopes EM Tools broadcast) and
// `after` (live node ids and edge triples of the Blender graph afterwards).
//
// Prints one JSON object: the answers as sent, and the same payloads with
// their `ts` taken away (what EM Tools sent before 9f97dd5a's peer existed).
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";

const [capturePath, emstudioArg] = process.argv.slice(2);
const EMSTUDIO = emstudioArg || `${process.env.HOME}/Documents/GitHub/EMStudio`;
const SRC = `${EMSTUDIO}/frontend/src/`;
const require = createRequire(`${EMSTUDIO}/frontend/package.json`);
const esbuild = require("esbuild");

const load = async (entry) => {
  const b = await esbuild.build({ entryPoints: [`${SRC}${entry}`], bundle: true,
                                  format: "esm", write: false, logLevel: "silent" });
  return import("data:text/javascript;base64," +
    Buffer.from(b.outputFiles[0].text).toString("base64"));
};
const H = await load("hub.ts");
const C = await load("crdt.ts");

const capture = JSON.parse(readFileSync(capturePath, "utf8"));

function run(payloads) {
  const section = structuredClone(capture.before);
  const answers = [];
  for (const payload of payloads) {
    let ops;
    try {
      ops = H.opsForLocalChange(structuredClone(payload));
    } catch (e) {
      answers.push({ op: payload.op, applied: false, reason: `not translated: ${e.message}` });
      continue;
    }
    for (const op of ops) {
      const r = C.applyOp(section, op);
      answers.push({ op: op.op, id: op.id ?? op.node_id ?? null, ts: op.ts ?? null,
                     applied: !!r.applied, reason: String(r.reason ?? "") });
    }
  }
  const nodes = C.liveNodes(section).map((n) => String(n.id)).sort();
  const edges = C.liveEdges(section)
    .map((e) => `${e.source}|${e.edge_type}|${e.target}`).sort();
  const createdAt = Object.fromEntries((section.edges ?? []).map(
    (e) => [String(e.id), (e.attributes ?? {}).created_at ?? null]));
  return { answers, nodes, edges, created_at: createdAt };
}

const stripped = capture.payloads.map((p) => {
  const q = structuredClone(p);
  delete q.ts;
  return q;
});
console.log(JSON.stringify({
  unstamped_reason: C.UNSTAMPED_REMOVAL,
  stamped: run(capture.payloads),
  unstamped: run(stripped),
}));
