// Koordinaten und Zuordnung der Ausstellungsorte in RI XIII berichtigen und ergänzen (#25).
// Aufruf über fix-places.sh bei jedem Start von setup; idempotent, trifft nur abweichende Regesten.
// Nur Regesten von RI XIII, nie die Ortsknoten: die teilen sich alle Abteilungen („Neustadt“ meint
// anderswo andere Orte). Der ursprüngliche Wert bleibt am Regest: placeOfIssue_ri, latLong_ri.
// Belege, Quellen und offene Orte: db/datenqualitaet/koordinaten.md

// 1. Falsch zugeordnete Orte. RI-Places kennt „Baden“ nur einmal je Schreibweise und setzt Baden im
// Aargau; nach dem Itinerar ist 1440–1467 Baden bei Wien gemeint, am 29.6.1473 Baden-Baden.
UNWIND [
  {orig: 'Baden', from: '1440-01-01', to: '1467-12-31', place: 'Baden (Niederösterreich)'},
  {orig: 'Baden', from: '1473-06-29', to: '1473-06-29', place: 'Niederbaden'},
  {orig: 'Prag {recte: Graz}', from: '1461-09-03', to: '1461-09-03', place: 'Graz'}
] AS fix
MATCH (r:Regesta {origPlaceOfIssue: fix.orig})-[:PART_OF]->(:Volume)-[:PART_OF]->(:Department {label: 'RI13'})
WHERE fix.from <= r.startDate <= fix.to AND r.placeOfIssue <> fix.place
MATCH (target:Place {label: fix.place})
WITH r, fix, target ORDER BY target.uuid
WITH r, fix, head(collect(target)) AS target
SET r.placeOfIssue_ri = coalesce(r.placeOfIssue_ri, r.placeOfIssue), r.placeOfIssue = fix.place
WITH r, fix, target
CALL (r, fix) {
  MATCH (r)-[:HAS_ANNOTATION]->(a:Annotation {type: 'ri:placeOfIssue'})-[:REFERS_TO]->(p:Place)
  WHERE p.label <> fix.place
  // Eigener Typ statt Status: die Ortsabfragen brauchen so keinen zusätzlichen Filter.
  SET a.type = 'ri:placeOfIssue:rejected', a.fix_reason = 'ort-falsch-zugeordnet'
}
WITH r, fix, target
WHERE NOT EXISTS {
  (r)-[:HAS_ANNOTATION]->(:Annotation {type: 'ri:placeOfIssue'})-[:REFERS_TO]->(:Place {label: fix.place})
}
MERGE (a:Annotation {importKey: 'fix-places:' + r.uuid})
  ON CREATE SET a.uuid = randomUUID(), a.type = 'ri:placeOfIssue', a.label = 'placeOfIssue',
    a.original = r.origPlaceOfIssue, a.source = 'manual', a.fix_reason = 'ort-falsch-zugeordnet'
MERGE (r)-[:HAS_ANNOTATION]->(a)
MERGE (a)-[:REFERS_TO]->(target);

// 2. Koordinaten je placeOfIssue: [Ort in der Datenbank, Breite, Länge, Wikidata-ID, heutiger Ort].
UNWIND [
  // Falsch in RI-Places, meist Grad und Minuten als Dezimalzahl gelesen (47°04' 15°26' -> 47.04, 15.26)
  ['Graz', 47.07083, 15.43861, 'Q13298', 'Graz'],
  ['Venedig', 45.43972, 12.33194, 'Q641', 'Venedig'],
  ['Gent', 51.05361, 3.72528, 'Q1296', 'Gent'],
  ['Aalst (Flandern)', 50.93833, 4.03917, 'Q13121', 'Aalst'],
  ['Heidelberg', 49.40936, 8.69472, 'Q2966', 'Heidelberg'],
  ['Florenz', 43.77139, 11.25417, 'Q2044', 'Florenz'],
  ['Koblenz', 50.35972, 7.59778, 'Q3104', 'Koblenz'],
  ['Germersheim', 49.21667, 8.36667, 'Q22629', 'Germersheim'],
  ['Genua', 44.40722, 8.93389, 'Q1449', 'Genua'],
  ['Ingolstadt', 48.76306, 11.425, 'Q3004', 'Ingolstadt'],
  ['Rom', 41.89306, 12.48278, 'Q220', 'Rom'],
  ['Bozen', 46.49811, 11.35478, 'Q6526', 'Bozen'],
  ['Waldshut', 47.62306, 8.21444, 'Q505433', 'Waldshut-Tiengen'],
  // Beide Regesten vom 18.9.1477, eines mit „Lens en Artois“; RI-Places setzt teils Lens in Belgien
  ['Lens', 50.43302, 2.82791, null, 'Lens (Pas-de-Calais)'],
  // Neu zugeordnete Regesten aus Schritt 1
  ['Baden (Niederösterreich)', 48.0075, 16.23444, 'Q486450', 'Baden bei Wien'],
  ['Niederbaden', 48.76194, 8.24083, 'Q4100', 'Baden-Baden'],
  // Koordinaten fehlen; Werte aus RI-Places für denselben Ort an anderen Regesten
  ['Neustadt', 47.80485, 16.23196, 'Q131612', 'Wiener Neustadt'],
  ['Wiener Neustadt', 47.80485, 16.23196, 'Q131612', 'Wiener Neustadt'],
  ['Brüssel', 50.85045, 4.34878, null, 'Brüssel'],
  ['Brügge', 51.20892, 3.22424, 'Q12994', 'Brügge'],
  ['Löwen', 50.87959, 4.70093, null, 'Löwen'],
  ['Zons', 51.12364, 6.84468, 'Q219964', 'Zons'],
  ['im kaiserlichen Heerlager gegen den Hz. von Burgund', 51.12364, 6.84468, 'Q219964', 'Zons'],
  ['Pusarnitz', 46.85269, 13.40784, 'Q1015350', 'Pusarnitz'],
  ['Poserniz', 46.85269, 13.40784, 'Q1015350', 'Pusarnitz'],
  // Koordinaten fehlen; Werte aus Wikidata
  ['Aalst in Flandern', 50.93833, 4.03917, 'Q13121', 'Aalst'],
  ['Abbeville', 50.10528, 1.83528, 'Q28520', 'Abbeville'],
  ['Araw.', 47.3923, 8.0446, 'Q14274', 'Aarau'],
  ['Cainone', 47.16694, 0.24278, 'Q194138', 'Chinon'],
  ['Corczyn', 50.29917, 20.80889, 'Q1008390', 'Nowy Korczyn'],
  ['Delft', 52.01167, 4.35917, 'Q690', 'Delft'],
  ['Drosendorf', 48.86806, 15.61694, 'Q660976', 'Drosendorf-Zissersdorf'],
  ['Emden', 53.36694, 7.20611, 'Q4174', 'Emden'],
  ['Engers', 50.4239, 7.54417, 'Q162681', 'Engers (Neuwied)'],
  ['Ex civitate Ulixibonensi', 38.70804, -9.13902, 'Q597', 'Lissabon'],
  ['Falkenstein', 48.72083, 16.58583, 'Q676080', 'Falkenstein (Niederösterreich)'],
  ['Freinstadt', 48.51167, 14.50611, 'Q143140', 'Freistadt'],
  ['Gelestorff', 48.49139, 16.12056, 'Q661931', 'Göllersdorf'],
  ['Grellenstein', 48.6586, 15.5145, 'Q2241290', 'Schloss Greillenstein'],
  ['Griven', 46.70444, 14.73278, 'Q696964', 'Griffen (Kärnten)'],
  ['Großenzersdorf', 48.2, 16.55, 'Q871555', 'Groß-Enzersdorf'],
  ['Grunperg', 49.49646, 13.58097, 'Q2244318', 'Grünberg (Zelená Hora) bei Nepomuk'],
  ['Grätz', 47.07083, 15.43861, 'Q13298', 'Graz'],
  ['Haderstorf', 48.45583, 15.72056, 'Q648067', 'Hadersdorf am Kamp'],
  ['Harenstein am Riger', 47.88083, 16.44556, 'Q662512', 'Hornstein (Burgenland)'],
  ['Hornstein/Ungarn', 47.88083, 16.44556, 'Q662512', 'Hornstein (Burgenland)'],
  ['Hulst', 51.3158, 4.0539, 'Q10073', 'Hulst'],
  ['im Feld vor Huy', 50.51667, 5.23333, 'Q207095', 'Huy'],
  ['In descensu n. exercituali prope villam Lewbersdorf.', 47.92861, 16.21667, 'Q695339', 'Leobersdorf'],
  ['In Rupibus scissi Leonis', 47.15667, 0.44861, 'Q1069583', 'Les Roches-Tranchelion (Avon-les-Roches)'],
  ['Ischl', 47.71153, 13.62393, 'Q250984', 'Bad Ischl'],
  ['Kaiserstuhl', 47.56861, 8.41917, 'Q67094', 'Kaiserstuhl (Aargau)'],
  ['Knittelfeld', 47.215, 14.82944, 'Q494621', 'Knittelfeld'],
  ['Kotzsee', 48.06667, 17.06667, 'Q680628', 'Kittsee'],
  ['Leonfelden', 48.52528, 14.29333, 'Q663179', 'Bad Leonfelden'],
  ['Lichtentann', 47.89826, 13.23496, 'Q1015403', 'Burg Lichtentann bei Henndorf'],
  ['Liptzk', 51.34063, 12.37473, 'Q2079', 'Leipzig'],
  ['Luntenburg', 48.75899, 16.88202, 'Q581478', 'Lundenburg (Břeclav)'],
  ['Luxemburg', 49.61139, 6.13, 'Q1842', 'Luxemburg'],
  ['Marmiroli', 45.21928, 10.75609, 'Q42351', 'Marmirolo'],
  ['Martberg', 48.66667, 16.18333, 'Q670341', 'Mailberg'],
  ['Meissaw', 48.573, 15.8298, 'Q661761', 'Maissau'],
  ['Murau', 47.11194, 14.17306, 'Q605054', 'Murau'],
  ['Mühlstatt', 46.80417, 13.58056, 'Q668044', 'Millstatt'],
  ['Neunkirchen', 47.72694, 16.08167, 'Q265948', 'Neunkirchen (Niederösterreich)'],
  ['Neunmarkt', 47.07083, 14.42278, 'Q18629419', 'Neumarkt in der Steiermark'],
  ['Ober-Cilli', 46.21972, 15.27167, 'Q3355366', 'Burg Ober-Cilli (Celje)'],
  ['Oberburg', 46.29604, 14.80766, 'Q2262884', 'Gornji Grad'],
  ['Palczel', 49.7825, 6.69139, 'Q640705', 'Pfalzel (Trier)'],
  ['Pesth', 47.5, 19.1, 'Q210205', 'Pest (Budapest)'],
  ['Pettau', 46.41861, 15.87139, 'Q15906', 'Ptuj'],
  ['Poherlitz', 48.98122, 16.52446, 'Q1641736', 'Pohrlitz (Pohořelice)'],
  ['Pont-à-Vendin', 50.47361, 2.88861, 'Q928920', 'Pont-à-Vendin'],
  ['Pruck an d. Mur', 47.41056, 15.26861, 'Q259893', 'Bruck an der Mur'],
  ['Rabtcz', 48.84806, 15.49306, 'Q510604', 'Raabs an der Thaya'],
  ['Radmannsdorf', 46.34252, 14.17208, 'Q604194', 'Radovljica'],
  ['Rechnitz', 47.30694, 16.43833, 'Q255604', 'Rechnitz'],
  ['Rechnitz in Ungarn', 47.30694, 16.43833, 'Q255604', 'Rechnitz'],
  ['Redege', 46.68972, 15.98861, 'Q698465', 'Bad Radkersburg'],
  ['Reichersberg', 48.33861, 13.36139, 'Q667387', 'Reichersberg'],
  ['Retz', 48.75692, 15.95133, 'Q140180', 'Retz'],
  ['Rheinfeld', 47.55389, 7.79583, 'Q269667', 'Rheinfelden (Aargau)'],
  ['Rissel', 50.63194, 3.0575, 'Q648', 'Lille'],
  ['Rothschild', 55.64167, 12.08083, 'Q26563', 'Roskilde'],
  ['Rugenwald', 54.42083, 16.41056, 'Q497138', 'Rügenwalde (Darłowo)'],
  ['Saint-Omer', 50.74833, 2.26083, 'Q208793', 'Saint-Omer'],
  ['Sarwar', 47.25389, 16.93528, 'Q843043', 'Sárvár'],
  ['Schiedam', 51.91667, 4.4, 'Q204709', 'Schiedam'],
  ['Schretenthal', 48.71667, 15.9, 'Q666958', 'Schrattenthal'],
  ['Senfftriz Feistritz.', 46.39414, 15.57073, 'Q15917', 'Windisch-Feistritz (Slovenska Bistrica)'],
  ['Senlis', 49.20722, 2.58667, 'Q126668', 'Senlis'],
  ['Sint-Truiden', 50.81667, 5.18333, 'Q37792', 'Sint-Truiden'],
  ['Sitten', 46.23045, 7.36606, 'Q68136', 'Sitten (Wallis)'],
  ['Slewss in Flanndern', 51.35, 3.5, 'Q10080', 'Sluis'],
  ['Sonnberg', 48.5406, 16.0581, 'Q2301764', 'Sonnberg (Hollabrunn)'],
  ['Spitz', 48.36583, 15.41389, 'Q676596', 'Spitz (Niederösterreich)'],
  ['St. Lambrecht', 47.06667, 14.3, 'Q684426', 'St. Lambrecht (Steiermark)'],
  ['Stein in Krain', 46.22498, 14.60966, 'Q15883', 'Kamnik'],
  ['Steyereck', 48.28361, 14.36667, 'Q662757', 'Steyregg'],
  ['Stockach', 47.85139, 9.01139, 'Q61752', 'Stockach'],
  ['Stockerau', 48.38583, 16.21083, 'Q494283', 'Stockerau'],
  ['Thononii', 46.37056, 6.47972, 'Q206165', 'Thonon-les-Bains'],
  ['Tiernstein', 48.39556, 15.52028, 'Q668600', 'Dürnstein (Wachau)'],
  ['Trautmannsdorf', 48.02222, 16.63472, 'Q670580', 'Trautmannsdorf an der Leitha'],
  ['Trawnkirchen', 47.84539, 13.79074, 'Q259710', 'Traunkirchen'],
  ['Ujvar', 47.05917, 16.32306, 'Q279823', 'Güssing (Németújvár)'],
  ['Umbse', 47.23944, 10.73806, 'Q254107', 'Imst'],
  ['Vorchtenstein', 47.70974, 16.33169, 'Q877030', 'Burg Forchtenstein'],
  ['Waidhofen an der Tey', 48.81667, 15.28333, 'Q660060', 'Waidhofen an der Thaya'],
  ['Weidenholz', 48.3332, 13.8529, 'Q1476189', 'Schloss Weidenholz'],
  ['Weiteneck', 48.23, 15.294, 'Q30013340', 'Burg Weitenegg'],
  ['Wernstein', 48.50861, 13.46028, 'Q666870', 'Wernstein am Inn'],
  ['Zell am Untersee', 47.73694, 8.96972, 'Q16113', 'Radolfzell am Bodensee'],
  ['castrum Clivis', 51.79, 6.14, 'Q6842', 'Kleve'],
  ['castrum Montiliorum prope Turonis', 47.38278, 0.66056, 'Q638089', 'Schloss Plessis-lès-Tours']
] AS row
WITH row[0] AS place, toString(row[1]) AS lat, toString(row[2]) AS lon, row[3] AS wikidata, row[4] AS name
MATCH (:Department {label: 'RI13'})<-[:PART_OF]-(:Volume)<-[:PART_OF]-(r:Regesta)
WHERE trim(r.placeOfIssue) = place
  AND (r.nLatLong IS NULL OR coalesce(r.latLong, '') <> lat + ',' + lon
       OR point.distance(r.nLatLong, point({latitude: toFloat(lat), longitude: toFloat(lon)})) > 1)
SET r.latLong_ri = coalesce(r.latLong_ri, r.latLong, ''),
    r.latitude = lat, r.longitude = lon, r.latLong = lat + ',' + lon,
    r.nLatLong = point({latitude: toFloat(lat), longitude: toFloat(lon)}),
    r.placeWikidataId = wikidata, r.placeModern = name;
