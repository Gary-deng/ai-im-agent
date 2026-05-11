import { RouteState } from "../types";

export function RouteIndicator({ route }: { route: RouteState }) {
  const label =
    route.path === "fast_path"
      ? `⚡ 快速路径${route.intent ? ` / ${route.intent}` : ""}`
      : route.path === "agent_loop"
        ? "🤖 深度推理路径"
        : "未路由";
  const conf = typeof route.confidence === "number" ? ` (置信度: ${route.confidence.toFixed(2)})` : "";
  return <div className="route">当前路由：{label}{conf}</div>;
}
