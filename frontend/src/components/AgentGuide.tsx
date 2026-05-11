export function AgentGuide() {
  return (
    <div className="guide">
      <h4>使用说明与 Agent 能力</h4>
      <div className="guide-item">
        <b>⚡ 快速路径 Agent（Fast Path）</b>
        <div>处理高频、单意图请求，延迟更低。适合翻译、摘要、基础问答、转人工。</div>
      </div>
      <div className="guide-item">
        <b>🤖 深度推理 Agent（Agent Loop）</b>
        <div>处理多意图或复杂请求，可按需调用工具（画像、知识库、摘要、翻译、转人工）。</div>
      </div>
      <div className="guide-item">
        <b>你可以这样试</b>
        <div>翻译：帮我翻译 hello world</div>
        <div>摘要：总结一下我们刚才聊了什么</div>
        <div>复杂：除了翻译，再帮我总结一下重点</div>
      </div>
      <div className="guide-tip">
        提示：每条助手回复下面的 <b>👍/👎/↩️</b> 可提交反馈，<b>↩️</b> 会强制走深度推理重试。
      </div>
    </div>
  );
}
