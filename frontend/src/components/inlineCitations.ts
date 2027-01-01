import type { Source } from '../types/source'

type MarkdownNode = {
  type: string
  value?: string
  url?: string
  children?: MarkdownNode[]
}

const escapeRegex = (value: string) => value.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
const regestSignature = /^(?:\[RI\s+[^\]]+\]|RI\s+\S+|H\.|Heft\b|Suppl\.|Supplement\b|Chmel\b)/i

// Work on parsed text nodes so Markdown syntax, links, and code stay untouched.
export function inlineCitations(sources: Source[]) {
  const identifiers = [...new Set(sources.map((source) => source.identifier).filter((identifier) => regestSignature.test(identifier)))]
    .sort((a, b) => b.length - a.length)
  if (!identifiers.length) return () => {}
  const signature = new RegExp(`(^|[^\\w])(${identifiers.map(escapeRegex).join('|')})(?![\\w/]|-[\\w]|\\.[0-9])`, 'g')

  function visit(node: MarkdownNode) {
    if (!node.children || ['link', 'linkReference', 'code', 'inlineCode', 'html'].includes(node.type)) return
    node.children = node.children.flatMap((child) => {
      if (child.type !== 'text' || !child.value) {
        visit(child)
        return [child]
      }
      const result: MarkdownNode[] = []
      let end = 0
      for (const match of child.value.matchAll(signature)) {
        const start = match.index + match[1].length
        if (start > end) result.push({ type: 'text', value: child.value.slice(end, start) })
        result.push({ type: 'link', url: `#source-citation-${encodeURIComponent(match[2])}`, children: [{ type: 'text', value: match[2] }] })
        end = start + match[2].length
      }
      if (!result.length) return [child]
      if (end < child.value.length) result.push({ type: 'text', value: child.value.slice(end) })
      return result
    })
  }

  return visit
}
