// Import der geprüften LLM-Ergänzung (db/import/llm/*.csv) nach dem RI-Import.
// Aufruf über import-llm-once.sh: cypher-shell -P "version => 'v2'" -f import-llm.cyp
// Die CSV-Dateien liegen im Import-Ordner von Neo4j unter llm/ (Bind-Mount in docker-compose.yml).
// Idempotent: MERGE über importKey, ein Abbruch kann durch erneuten Start fortgesetzt werden.
// Regesten über die deterministische uuid, Entities über die feste Register-ID (Annotation type 'xmlId').

CREATE INDEX annotation_import_key_rindex IF NOT EXISTS FOR (a:Annotation) ON (a.importKey);
CREATE INDEX annotation_value_index IF NOT EXISTS FOR (a:Annotation) ON (a.value);
CREATE INDEX regesta_uuid_index IF NOT EXISTS FOR (r:Regesta) ON (r.uuid);
CALL db.awaitIndexes(600);

LOAD CSV WITH HEADERS FROM 'file:///llm/legal_acts_' + $version + '.csv' AS row
CALL (row) {
  MATCH (r:Regesta {uuid: row.regest_uuid})
  MERGE (a:Annotation {importKey: row.importKey})
    ON CREATE SET a.uuid = randomUUID(), a.type = 'ri:legalAct', a.label = 'ri:legalAct',
      a.act = row.act, a.object = row.object, a.year_ref = row.year_ref, a.amount = row.amount,
      a.evidence = row.evidence, a.evidence_field = row.evidence_field, a.confidence = toFloat(row.confidence),
      a.source = 'llm', a.model = row.model, a.prompt_version = $version, a.status = 'unreviewed',
      a.created = datetime()
  MERGE (r)-[:HAS_ANNOTATION]->(a)
} IN TRANSACTIONS OF 1000 ROWS;

LOAD CSV WITH HEADERS FROM 'file:///llm/roles_' + $version + '.csv' AS row
CALL (row) {
  MATCH (r:Regesta {uuid: row.regest_uuid})
  MATCH (:Annotation {value: row.entity_xmlId, type: 'xmlId'})<-[:HAS_ANNOTATION]-(e:Entity)
  MERGE (a:Annotation {importKey: row.importKey})
    ON CREATE SET a.uuid = randomUUID(), a.type = 'ri:appearsIn', a.label = 'ri:appearsIn',
      a.role = row.role, a.register_role = row.register_role,
      a.evidence = row.evidence, a.evidence_field = row.evidence_field, a.confidence = toFloat(row.confidence),
      a.source = 'llm', a.model = row.model, a.prompt_version = $version, a.status = 'unreviewed',
      a.created = datetime()
  MERGE (e)-[:HAS_ANNOTATION]->(a)
  MERGE (a)-[:REFERS_TO]->(r)
} IN TRANSACTIONS OF 1000 ROWS;
