// Korrekturen der LLM-Ergänzung $base (Version $version, #154), nach import-llm.cyp.
// Aufruf über fix-llm-once.sh: cypher-shell -P "base => 'v2'" -P "version => 'v2.1'" -f fix-llm.cyp
// Idempotent: jede Regel trifft nur noch nicht korrigierte Annotationen, der Import nutzt MERGE über importKey.
// Der ursprüngliche Wert bleibt erhalten (status_llm, year_ref_llm), der Grund steht in fix_reason.

// Regel 1: Kanzleirollen stammen aus dem Kanzleivermerk (Prompt-Regel der Extraktion).
MATCH (a:Annotation {type: 'ri:appearsIn', source: 'llm', prompt_version: $base})
WHERE a.role IN ['relator', 'registrator', 'chancery'] AND coalesce(a.evidence_field, '') <> 'VersoNote'
  AND coalesce(a.status, '') <> 'rejected'
SET a.status_llm = a.status, a.status = 'rejected',
    a.fix_reason = 'kanzleirolle-ohne-kanzleivermerk', a.fix_version = $version;

// Regel 2: Das Steuerjahr einer Quittung muss im Regest oder im Kanzleivermerk stehen, den Texten,
// die das Modell gesehen hat. Ohne Jahreszahl (z. B. „letztem Martinstag“) wird es ebenfalls geleert.
MATCH (r:Regesta)-[:HAS_ANNOTATION]->(a:Annotation {type: 'ri:legalAct', source: 'llm', prompt_version: $base})
WHERE a.act = 'receipt' AND a.year_ref IS NOT NULL
WITH r, a, [y IN range(1000, 1999) WHERE a.year_ref CONTAINS toString(y) | toString(y)] AS years
WITH a, years, reduce(s = '', t IN COLLECT {
  MATCH (r)<-[:PART_OF]-(c:Content) WHERE c:Summary OR c:VersoNote RETURN coalesce(c.text, '')
} | s + ' ' + t) AS seen
WHERE size(years) = 0 OR any(y IN years WHERE NOT seen CONTAINS y)
SET a.year_ref_llm = a.year_ref, a.year_ref = null,
    a.fix_reason = 'steuerjahr-ohne-beleg', a.fix_version = $version;

// Stufe 2: Zahler aus der Nachprüfung (extraction verify-payer), Format wie roles_<base>.csv.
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
