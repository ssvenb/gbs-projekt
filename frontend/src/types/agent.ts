
export type AgentActivityStatus =
  | 'running'
  | 'success'
  | 'error';

export interface AgentActivity {
  id: string;
  toolName: string;
  description?: string;
  status: AgentActivityStatus;
  arguments?: Record<string, unknown>;
  summary?: Record<string, unknown>;
}
