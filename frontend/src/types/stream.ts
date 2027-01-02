
import type { Visualization } from './visualization';
import type { Source } from './source';
import type { TokenUsage } from './chat';

export type StreamEvent =
  | {
      event: 'round_start';
      data: { round: number };
    }
  | {
      event: 'reasoning_delta';
      data: { text: string };
    }
  | {
      event: 'answer_delta';
      data: { text: string };
    }
  | {
      event: 'tool_start';
      data: {
        id: string;
        name: string;
        arguments?: Record<string, unknown>;
      };
    }
  | {
      event: 'tool_end';
      data: {
        id: string;
        status: 'success' | 'error';
        summary?: Record<string, unknown>;
      };
    }
  | {
      event: 'sources';
      data: { sources: Source[] };
    }
  | {
      event: 'visualization';
      data: { visualization: Visualization };
    }
  | {
      event: 'usage';
      data: TokenUsage;
    }
  | {
      event: 'metadata';
      data: { model: string; duration_seconds: number };
    }
  | {
      event: 'error';
      data: { message: string };
    }
  | {
      event: 'done';
      data: Record<string, never>;
    };
