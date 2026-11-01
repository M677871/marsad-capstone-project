export function Topic({ id, title, children }) {
  return (
    <section aria-labelledby={id} className="help-topic">
      <h2 id={id}>{title}</h2>
      {children}
    </section>
  );
}
