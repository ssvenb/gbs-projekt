import type { StreamEvent } from '../types/stream'
import type { Source } from '../types/source'
import type { Visualization } from '../types/visualization'
import type { TokenUsage } from '../types/chat'
import { ChatRequestError } from './chatErrors'

export type ChatResponse = {
    answer: string
    sources: Source[]
    visualization: Visualization
    usage?: TokenUsage
    model?: string
    duration_seconds?: number
}

function isTokenCount(value: unknown): value is number {
    return typeof value === 'number' && Number.isSafeInteger(value) && value >= 0
}

function parseTokenUsage(payload: string): TokenUsage | undefined {
    let value: unknown
    try {
        value = JSON.parse(payload)
    } catch {
        return undefined
    }

    if (value === null || typeof value !== 'object' ||
        !('input_tokens' in value) || !('output_tokens' in value) || !('llm_calls' in value)) {
        return undefined
    }

    const { input_tokens, output_tokens, llm_calls } = value
    if ((input_tokens === null || isTokenCount(input_tokens)) &&
        (output_tokens === null || isTokenCount(output_tokens)) && isTokenCount(llm_calls)) {
        return { input_tokens, output_tokens, llm_calls }
    }
    return undefined
}

export async function sendChatMessage(
    message: string,
    sessionId: string
): Promise<ChatResponse> {
    const response = await fetch('/api/chat', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json'
        },
        body: JSON.stringify({ message, session_id: sessionId })
    })

    if (!response.ok) {
        throw new Error('Der KI-Dienst ist derzeit nicht verfügbar. Bitte versuche es später erneut.')
    }

    return await response.json() as ChatResponse
}

export async function streamChatMessage(
    message: string,
    sessionId: string,
    onEvent: (event: StreamEvent) => void,
    signal?: AbortSignal
): Promise<void> {
    let response: Response
    try {
        response = await fetch('/api/chat/stream', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'Accept': 'text/event-stream'
            },
            body: JSON.stringify({ message, session_id: sessionId }),
            signal,
        })
    } catch (error) {
        if (error instanceof TypeError) throw new ChatRequestError('network', undefined, error)
        throw error
    }

    if (!response.ok) {
        throw new ChatRequestError('http', response.status)
    }

    if(!response.body) {
        throw new Error('Streaming response body is unavailable')
    }

    const reader = response.body.getReader()
    const decoder = new TextDecoder('utf-8')
    
    let buffer = ''
    let completed = false

    function processEvent(block: string) {
        const lines = block.split('\n')
        let eventName = ''
        const dataLines: string[] = []

        for (const line of lines) {
            if (line.startsWith('event:')) {
                eventName = line.slice(6).trim()
            } else if (line.startsWith('data:')) {
                dataLines.push(line.slice(5).trim())
            }
        }

        if (!eventName || dataLines.length === 0) return

        const payload = dataLines.join('\n')
        if (eventName === 'usage') {
            const usage = parseTokenUsage(payload)
            if (usage) onEvent({ event: 'usage', data: usage })
            return
        }

        let data: unknown
        try { data = JSON.parse(payload) } catch {
            if (eventName === 'metadata') return
            throw new Error('Invalid SSE payload')
        }
        if (eventName === 'metadata') {
            if (data === null || typeof data !== 'object' ||
                !('model' in data) || typeof data.model !== 'string' || !data.model.trim() ||
                !('duration_seconds' in data) || typeof data.duration_seconds !== 'number' ||
                !Number.isFinite(data.duration_seconds) || data.duration_seconds < 0) return
            onEvent({ event: 'metadata', data: { model: data.model, duration_seconds: data.duration_seconds } })
            return
        }
        if (eventName === 'tool_start' || eventName === 'tool_end') {
            if (data === null || typeof data !== 'object' ||
                !('id' in data) || typeof data.id !== 'string') return
            if (eventName === 'tool_start' && (!('name' in data) || typeof data.name !== 'string')) return
            if (eventName === 'tool_end' && (!('status' in data) || !['success', 'error'].includes(String(data.status)))) return
            const field = eventName === 'tool_start' ? 'arguments' : 'summary'
            const toolData = data as Record<string, unknown>
            if (field in toolData && (toolData[field] === null || typeof toolData[field] !== 'object' || Array.isArray(toolData[field]))) {
                delete toolData[field]
            }
        }

        const event = {
            event: eventName,
            data,
        } as StreamEvent

        if (event.event === 'visualization') {
            const visualization = event.data?.visualization
            if (!Array.isArray(visualization?.map) || !Array.isArray(visualization?.timeline)) return
        }

        onEvent(event)

        if (event.event === 'done') {
            completed = true
        }
    }

    try {
        while (true) {
            const { value, done } = await reader.read()

            if (done) break

            buffer += decoder.decode(value, {stream:true})
            buffer = buffer.replace(/\r\n/g, '\n')

            let separatorIndex: number
            while ((separatorIndex = buffer.indexOf('\n\n')) !== -1) {
                const block = buffer.slice(0, separatorIndex)
                buffer = buffer.slice(separatorIndex + 2)

                processEvent(block)
            }
        }

        buffer += decoder.decode()

        if (buffer.trim()) {
            processEvent(buffer)
        }

        if (!completed) {
            throw new Error('Streaming ended without a done event!')
        }
    } finally {
        reader.releaseLock()
    }
}
