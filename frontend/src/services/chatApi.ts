export type ChatResponse = {
    answer: string
    sources: string[]
    visualization: Record<string, unknown> | null
}

export async function sendChatMessage(
    message: string
): Promise<ChatResponse> {
    const response = await fetch('/api/chat', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json'
        },
        body: JSON.stringify({ message })
    })

    if (!response.ok) {
        throw new Error(`Chat API request failed with status ${response.status}`)
    }

    return await response.json() as ChatResponse
}