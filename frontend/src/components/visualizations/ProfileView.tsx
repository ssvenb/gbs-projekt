import type { Source } from '../../types/source'
import type { ExternalProfile, ProfileLink, ProfilePosition } from '../../types/visualization'
import type { NetworkNode } from '../../types/visualization'

type ProfileViewProps = {
  sources: Source[]
  externalProfiles: ExternalProfile[]
  selectedPerson?: NetworkNode | null
}

function externalUrl(value: string | null, host: string, path: RegExp): string | null {
  if (!value) return null
  try {
    const url = new URL(value)
    return url.protocol === 'https:' && url.hostname === host && path.test(url.pathname) ? value : null
  } catch {
    return null
  }
}

function linkedValues(label: string, entries: ProfileLink[] | ProfilePosition[]) {
  if (!entries.length) return null
  return (
    <div className="profile-relation" key={label}>
      <dt>{label}</dt>
      <dd>{entries.map((entry, index) => {
        const url = externalUrl(entry.url, 'www.wikidata.org', /^\/wiki\/Q[0-9]+$/)
        const position = 'start' in entry ? [entry.start, entry.end].filter(Boolean).join(' – ') : ''
        return <span key={`${entry.qid}-${index}`}>
          {index > 0 && ', '}
          {url ? <a href={url} target="_blank" rel="noopener noreferrer">{entry.label || entry.qid}</a> : entry.label || entry.qid}
          {position && ` (${position})`}
        </span>
      })}</dd>
    </div>
  )
}

export function ProfileView({ sources, externalProfiles, selectedPerson }: ProfileViewProps) {
  const external = externalProfiles.filter((entry) => entry?.source?.name === 'Wikidata' && entry.source.external === true)

  return (
    <div className="profile-view">
      <section className="profile-section" aria-labelledby="profile-graph-title">
        <h3 id="profile-graph-title">Daten aus dem RI-Graphen</h3>
        {selectedPerson && (
          <article className="profile-record" data-person-uuid={selectedPerson.uuid}>
            <h4>{selectedPerson.label || selectedPerson.uuid}</h4>
            <dl>
              <dt>Kennung im RI-Graphen</dt><dd>{selectedPerson.uuid}</dd>
              {selectedPerson.pagerank !== null && <><dt>PageRank</dt><dd>{selectedPerson.pagerank}</dd></>}
              {selectedPerson.degree !== null && <><dt>Kontakte</dt><dd>{selectedPerson.degree}</dd></>}
              {selectedPerson.community !== null && <><dt>Community</dt><dd>{selectedPerson.community}</dd></>}
            </dl>
          </article>
        )}
        {sources.length ? (
          <>
            <p>Regesten aus dieser Antwort</p>
            <ul className="profile-records">
              {sources.map((source) => (
                <li key={source.identifier}>
                  <strong>{source.identifier}</strong>
                  {source.date && <span>Datum: {source.date}</span>}
                  {source.place && <span>Ausstellungsort: {source.place}</span>}
                  {[...source.entities, ...source.roles].filter((role) => role.label).map((role, index) => (
                    <span key={`${role.uuid}-${role.role}-${index}`}>
                      {role.label}{role.role ? ` · ${role.role}` : ''}
                    </span>
                  ))}
                  {source.url && <a href={source.url} target="_blank" rel="noopener noreferrer">Regest bei Regesta Imperii öffnen</a>}
                </li>
              ))}
            </ul>
          </>
        ) : !selectedPerson && <p>Keine RI-Graph-Daten für diese Antwort verfügbar.</p>}
      </section>

      <section className="profile-section profile-external" aria-labelledby="profile-external-title">
        <h3 id="profile-external-title">Externe Quelle: Wikidata/Wikipedia</h3>
        {external.length ? external.map(({ source, profile }) => {
          const sourceUrl = externalUrl(source.url, 'www.wikidata.org', /^\/$/)
          const itemUrl = externalUrl(profile.url, 'www.wikidata.org', /^\/wiki\/Q[0-9]+$/)
          const wikipedia = externalUrl(profile.wikipedia, 'de.wikipedia.org', /^\/wiki\/\S+$/)
          const image = externalUrl(profile.image, 'commons.wikimedia.org', /^\/wiki\/File:\S+$/)
          const relations: [string, ProfileLink[] | ProfilePosition[]][] = [
            ['Geburtsort', profile.birth_place], ['Sterbeort', profile.death_place],
            ['Ämter', profile.positions], ['Berufe', profile.occupations],
            ['Vater', profile.father], ['Mutter', profile.mother],
            ['Ehepartner', profile.spouses], ['Kinder', profile.children],
            ['Land', profile.country], ['Liegt in', profile.located_in],
          ]
          return (
            <article className="profile-record" key={profile.qid}>
              <h4>{profile.label || profile.qid}</h4>
              {profile.description && <p>{profile.description}</p>}
              <dl>
                <dt>Typ</dt><dd>{profile.kind === 'person' ? 'Person' : profile.kind === 'place' ? 'Ort' : 'Sonstiges'}</dd>
                {profile.birth && <><dt>Geboren</dt><dd>{profile.birth}</dd></>}
                {profile.death && <><dt>Gestorben</dt><dd>{profile.death}</dd></>}
                {profile.gnd && <><dt>GND</dt><dd>{profile.gnd}</dd></>}
                {profile.latitude !== null && profile.longitude !== null && (
                  <><dt>Koordinaten</dt><dd>{profile.latitude}, {profile.longitude}</dd></>
                )}
                {relations.map(([label, entries]) => linkedValues(label, entries))}
              </dl>
              <div className="profile-links">
                {itemUrl && <a href={itemUrl} target="_blank" rel="noopener noreferrer">Wikidata-Eintrag</a>}
                {wikipedia && <a href={wikipedia} target="_blank" rel="noopener noreferrer">Wikipedia-Artikel</a>}
                {image && <a href={image} target="_blank" rel="noopener noreferrer">Bild bei Wikimedia Commons</a>}
              </div>
              <p className="profile-attribution">
                Quelle: {sourceUrl ? <a href={sourceUrl} target="_blank" rel="noopener noreferrer">{source.name}</a> : source.name}
                {' · '}{source.license}{source.note && ` · ${source.note}`}
              </p>
            </article>
          )
        }) : <p>Keine externen Steckbriefdaten verfügbar.</p>}
      </section>
    </div>
  )
}
