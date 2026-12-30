import type { ReactNode } from "react";

interface Props {
  title: string;
  icon?: ReactNode;
  right?: ReactNode;
  children: ReactNode;
  className?: string;
  bodyClassName?: string;
}

/** Consistent section card used across all lab pages. */
export function SectionCard({
  title,
  icon,
  right,
  children,
  className = "",
  bodyClassName = "",
}: Props) {
  return (
    <section
      className={`rounded-xl border border-slate-800 bg-slate-900/50 ${className}`}
    >
      <header className="flex items-center justify-between gap-2 border-b border-slate-800/80 px-4 py-2.5">
        <h3 className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-slate-400">
          {icon}
          {title}
        </h3>
        {right}
      </header>
      <div className={`p-4 ${bodyClassName}`}>{children}</div>
    </section>
  );
}
