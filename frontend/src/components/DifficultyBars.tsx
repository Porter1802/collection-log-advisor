export function barColour(pct: number): string {
  if (pct >= 1) return "#00c600";
  if (pct >= 0.75) return "#ffed00";
  if (pct >= 0.25) return "#f88600";
  return "#e40303";
}

export interface Bar {
  label: string;
  completed: number;
  count: number;
}

export function DifficultyBars({ title, bars }: { title: string; bars: Bar[] }) {
  return (
    <div className="bars">
      <h3>{title}</h3>
      {bars.map((b) => {
        const pct = b.count === 0 ? 0 : b.completed / b.count;
        return (
          <div className="bar-row" key={b.label}>
            <span className="bar-label">{b.label}</span>
            <div className="bar-track">
              <div
                className="bar-fill"
                style={{ width: `${pct * 100}%`, background: barColour(pct) }}
              />
              <span className="bar-text">
                {b.completed}/{b.count}
              </span>
            </div>
          </div>
        );
      })}
    </div>
  );
}
