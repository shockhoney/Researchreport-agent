import type { ResearchFormState } from "../lib/types";

interface Props {
  value: ResearchFormState;
  isSubmitting: boolean;
  error: string | null;
  onChange: (next: ResearchFormState) => void;
  onSubmit: () => void;
}

export function ResearchForm({ value, isSubmitting, error, onChange, onSubmit }: Props) {
  return (
    <form
      className="space-y-5"
      onSubmit={(event) => {
        event.preventDefault();
        onSubmit();
      }}
    >
      <label className="block space-y-2">
        <span className="text-sm font-semibold text-accent-soft">调研主题 Topic</span>
        <input
          className="ui-input"
          name="topic"
          type="text"
          value={value.topic}
          onChange={(event) => onChange({ ...value, topic: event.target.value })}
          placeholder="例如：AI 面试辅助工具市场"
          autoComplete="off"
          required
        />
      </label>

      <label className="block space-y-2">
        <span className="text-sm font-semibold text-accent-soft">调研目标 Goal</span>
        <textarea
          className="ui-textarea"
          name="goal"
          value={value.goal}
          onChange={(event) => onChange({ ...value, goal: event.target.value })}
          placeholder="例如：梳理市场、核心玩家、商业模式和求职机会"
          rows={5}
          required
        />
      </label>

      <label className="block space-y-2">
        <span className="text-sm font-semibold text-accent-soft">重点问题 Focus points</span>
        <textarea
          className="ui-textarea"
          name="focus_points"
          value={value.focusPointsText}
          onChange={(event) => onChange({ ...value, focusPointsText: event.target.value })}
          placeholder={"One question per line\n市场规模\n主要竞品\n用户痛点\n商业化路径"}
          rows={7}
          required
        />
        <p className="text-sm text-muted">每行一个问题，后续会拆成检索和写作节点。</p>
      </label>

      {error ? (
        <div className="rounded-2xl border border-rose-400/20 bg-rose-500/10 px-4 py-3 text-sm text-rose-200">
          {error}
        </div>
      ) : null}

      <button className="ui-button" type="submit" disabled={isSubmitting}>
        {isSubmitting ? "Creating job..." : "Create research job"}
      </button>
    </form>
  );
}
