export interface Bar {
  label: string;
  completed: number;
  count: number;
}

export function DifficultyBars({ title, bars }: { title: string; bars: Bar[] }) {
  return (
    <section className="panel bars">
      <h2>{title}</h2>
      {bars.map((b) => {
        const pct = b.count === 0 ? 0 : (b.completed / b.count) * 100;
        const full = b.count > 0 && b.completed >= b.count;
        return (
          <div className="bar-row" key={b.label} title={`${b.count - b.completed} left`}>
            <span className="bar-label">{b.label}</span>
            <span className="meter-track">
              <span className={full ? "meter-fill full" : "meter-fill"} style={{ width: `${pct}%` }} />
            </span>
            <span className="bar-text">
              {b.completed}/{b.count}
              {full && " ✓"}
            </span>
          </div>
        );
      })}
    </section>
  );
}
