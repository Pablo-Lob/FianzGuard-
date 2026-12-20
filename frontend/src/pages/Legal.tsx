import { useI18n } from '../i18n/index.tsx';

export function Legal() {
  const { t } = useI18n();
  const legal = t.legal;

  return (
    <article className="narrow">
      <h1>{legal.title}</h1>
      <p className="alert alert-warn">{legal.draft}</p>
      {legal.sections.map((section) => (
        <section key={section.title}>
          <h2>{section.title}</h2>
          <ul>
            {section.items.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </section>
      ))}
      <p className="hint">{legal.deposit}</p>
    </article>
  );
}
