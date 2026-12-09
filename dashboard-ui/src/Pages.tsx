export function Privacy() {
  return (
    <article className="prose">
      <h1 className="heading-3">Privacy</h1>
      <p className="body-3">
        This dashboard reads BudgetPilot's local database and changes nothing in it. It is served on 127.0.0.1, refuses
        requests addressed to any other host, makes no outside requests and sets no cookies.
      </p>
      <p className="body-3">
        BudgetPilot keeps its data in its home folder, normally .budgetpilot in your user directory. This includes failure
        messages and the full text of trimmed command output.
      </p>
      <a className="button button-md" href="#overview">Back to overview</a>
    </article>
  );
}

export function NotFound() {
  return (
    <article className="prose">
      <h1 className="heading-3">This view does not exist</h1>
      <p className="body-3">The address may be mistyped, or the view may have been renamed.</p>
      <a className="button button-md" href="#overview">Back to overview</a>
    </article>
  );
}
