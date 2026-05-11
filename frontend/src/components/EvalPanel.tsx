import { EvalStats } from "../types";

type Props = {
  stats: EvalStats | null;
};

export function EvalPanel({ stats }: Props) {
  if (!stats) {
    return <div className="eval">评测数据加载中...</div>;
  }

  const fastCount = stats.route_distribution.fast_path ?? 0;
  const agentCount = stats.route_distribution.agent_loop ?? 0;
  const total = fastCount + agentCount || 1;

  return (
    <div className="eval">
      <h4>评测面板</h4>
      <div>快速路径占比：{((fastCount / total) * 100).toFixed(1)}%</div>
      <div>Agent路径占比：{((agentCount / total) * 100).toFixed(1)}%</div>
      <div className="eval-block">
        <b>延迟（ms）</b>
        <div>Fast p95: {stats.latency_by_route.fast_path.p95}</div>
        <div>Agent p95: {stats.latency_by_route.agent_loop.p95}</div>
      </div>
      <div className="eval-block">
        <b>反馈</b>
        <div>👍: {stats.feedback_stats.overall.good ?? 0}</div>
        <div>👎: {stats.feedback_stats.overall.bad ?? 0}</div>
        <div>↩️: {stats.feedback_stats.overall.retry ?? 0}</div>
      </div>
    </div>
  );
}
