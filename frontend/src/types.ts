export type ChatMessage = {
  id: string;
  role: "user" | "assistant";
  text: string;
  turnId?: string;
};

export type RouteState = {
  path: string;
  intent?: string;
  confidence?: number;
};

export type EvalStats = {
  route_distribution: Record<string, number>;
  latency_by_route: {
    fast_path: { p50: number; p95: number; p99: number };
    agent_loop: { p50: number; p95: number; p99: number };
  };
  feedback_stats: {
    overall: Record<string, number>;
    by_intent: Record<string, Record<string, number>>;
  };
};
