import { UI_COPY } from "../lib/i18n";
import type { OutputLanguage } from "../lib/types";
import type { ResearchFormState } from "../lib/types";

interface Props {
  language: OutputLanguage;
  value: ResearchFormState;
  isSubmitting: boolean;
  error: string | null;
  onChange: (next: ResearchFormState) => void;
  onSubmit: () => void;
}

export function ResearchForm({ language, value, isSubmitting, error, onChange, onSubmit }: Props) {
  const copy = UI_COPY[language].form;

  return (
    <form
      className="research-form"
      onSubmit={(event) => {
        event.preventDefault();
        onSubmit();
      }}
    >
      <label className="field-block">
        <span>{copy.topic}</span>
        <input
          name="topic"
          type="text"
          value={value.topic}
          onChange={(event) => onChange({ ...value, topic: event.target.value })}
          placeholder={copy.topicPlaceholder}
          autoComplete="off"
          required
        />
      </label>

      <label className="field-block">
        <span>{copy.goal}</span>
        <textarea
          name="goal"
          value={value.goal}
          onChange={(event) => onChange({ ...value, goal: event.target.value })}
          placeholder={copy.goalPlaceholder}
          rows={4}
          required
        />
      </label>

      <label className="field-block">
        <span>{copy.focusPoints}</span>
        <textarea
          name="focus_points"
          value={value.focusPointsText}
          onChange={(event) => onChange({ ...value, focusPointsText: event.target.value })}
          placeholder={copy.focusPlaceholder}
          rows={6}
          required
        />
      </label>

      {error ? (
        <div className="form-alert" role="alert">
          {error}
        </div>
      ) : null}

      <button className="primary-command" type="submit" disabled={isSubmitting}>
        <span>{isSubmitting ? copy.submitting : copy.submit}</span>
        <span aria-hidden="true">-&gt;</span>
      </button>
    </form>
  );
}
