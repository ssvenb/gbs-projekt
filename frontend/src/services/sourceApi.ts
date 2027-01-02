export async function fetchRegestText(identifier: string, signal?: AbortSignal): Promise<string | null> {
  const response = await fetch(`/api/sources/regest?identifier=${encodeURIComponent(identifier)}`, { signal })
  if (!response.ok) throw new Error('Regestentext konnte nicht geladen werden')
  const result: unknown = await response.json()
  if (!result || typeof result !== 'object' || !('text' in result) ||
      (result.text !== null && typeof result.text !== 'string')) {
    throw new Error('Ungültiger Regestentext')
  }
  return result.text
}
