// FalkorDB graph mapping for the Phase 1 multimodal analysis record (#228).
// Companion to multimodality/mm_store.py::to_graph — the keys below are exactly the keys that
// function emits. Run the constraints once per graph; the MERGE blocks are parameterised so the
// Python mapper can write without string-building Cypher.

// ---------------------------------------------------------------------------- schema
CREATE CONSTRAINT IF NOT EXISTS FOR (n:Analysis) REQUIRE n.analysis_id IS UNIQUE;
CREATE CONSTRAINT IF NOT EXISTS FOR (n:Artefact) REQUIRE n.record_id IS UNIQUE;
CREATE CONSTRAINT IF NOT EXISTS FOR (n:Segment) REQUIRE n.segment_id IS UNIQUE;
CREATE CONSTRAINT IF NOT EXISTS FOR (n:Participant) REQUIRE n.participant_id IS UNIQUE;
CREATE CONSTRAINT IF NOT EXISTS FOR (n:SemioticResource) REQUIRE n.resource_id IS UNIQUE;
CREATE CONSTRAINT IF NOT EXISTS FOR (n:Mode) REQUIRE n.name IS UNIQUE;
CREATE CONSTRAINT IF NOT EXISTS FOR (n:Discourse) REQUIRE n.label IS UNIQUE;
CREATE CONSTRAINT IF NOT EXISTS FOR (n:Genre) REQUIRE n.label IS UNIQUE;

// Indexes for the two traversals the analysis actually needs: "which artefacts articulate this
// discourse" and "where does this signifier occur across artefacts".
CREATE INDEX IF NOT EXISTS FOR (n:SemioticResource) ON (n.signifier);
CREATE INDEX IF NOT EXISTS FOR (n:Discourse) ON (n.label);

// ---------------------------------------------------------------------------- write templates
// $analysis:    {analysis_id, schema_version, review_status, ontology_version}
MERGE (a:Analysis {analysis_id: $analysis.analysis_id})
SET a += $analysis;

MERGE (art:Artefact {record_id: $artefact.record_id})
SET art += $artefact;

MATCH (a:Analysis {analysis_id: $analysis.analysis_id})
MATCH (art:Artefact {record_id: $artefact.record_id})
MERGE (a)-[:DESCRIBES]->(art);

// $segments: [{segment_id, start, end, visual_content}]
UNWIND $segments AS seg
MERGE (s:Segment {segment_id: seg.segment_id})
SET s += seg
WITH s, $analysis.analysis_id AS aid
MATCH (a:Analysis {analysis_id: aid})
MERGE (a)-[:HAS_SEGMENT]->(s);

// $participants: [{participant_id, kind, role, description}]
UNWIND $participants AS p
MERGE (n:Participant {participant_id: p.participant_id})
SET n += p
WITH n, $analysis.analysis_id AS aid
MATCH (a:Analysis {analysis_id: aid})
MERGE (a)-[:DEPICTS]->(n);

// $interactions: [{from, to}]
UNWIND $interactions AS i
MATCH (x:Participant {participant_id: i.from})
MATCH (y:Participant {participant_id: i.to})
MERGE (x)-[:INTERACTS_WITH]->(y);

// $resources: [{resource_id, resource, signifier, signified, mode, metafunction}]
UNWIND $resources AS r
MERGE (sr:SemioticResource {resource_id: r.resource_id})
SET sr += r
MERGE (m:Mode {name: r.mode})
MERGE (sr)-[:IN_MODE]->(m)
WITH sr, $analysis.analysis_id AS aid
MATCH (a:Analysis {analysis_id: aid})
MERGE (a)-[:REALISES]->(sr);

// $discourse: {label}, $genre: {label}
MERGE (d:Discourse {label: $discourse.label})
MERGE (g:Genre {label: $genre.label})
MERGE (d)-[:IN_GENRE]->(g)
WITH d, $analysis.analysis_id AS aid
MATCH (a:Analysis {analysis_id: aid})
MERGE (a)-[:ARTICULATES]->(d);

// ---------------------------------------------------------------------------- read patterns
// Which artefacts articulate a discourse?
//   MATCH (a:Analysis)-[:ARTICULATES]->(d:Discourse {label: $label})
//         MATCH (a)-[:DESCRIBES]->(art:Artefact) RETURN art.record_id;
// Where does a signifier occur, and in which mode?
//   MATCH (sr:SemioticResource {signifier: $signifier})-[:IN_MODE]->(m:Mode)
//         RETURN sr.resource_id, m.name;
// Which participants interact, across artefacts?
//   MATCH (p:Participant)-[:INTERACTS_WITH]->(q:Participant) RETURN p.participant_id, q.participant_id;
