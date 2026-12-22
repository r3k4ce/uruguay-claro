import type { MouseEvent, ReactNode } from "react";

interface HubLinkProps {
  href: string;
  onNavigate?: (to: string) => void;
  className?: string;
  title?: string;
  role?: string;
  "aria-current"?: "page" | undefined;
  children: ReactNode;
}

export function HubLink({
  href,
  onNavigate,
  className,
  title,
  role,
  "aria-current": ariaCurrent,
  children,
}: HubLinkProps) {
  function handleClick(event: MouseEvent<HTMLAnchorElement>): void {
    if (!onNavigate || event.metaKey || event.ctrlKey || event.shiftKey || event.button !== 0) {
      return;
    }
    if (!href.startsWith("/")) {
      return;
    }
    event.preventDefault();
    onNavigate(href);
  }

  return (
    <a
      href={href}
      onClick={handleClick}
      className={className}
      title={title}
      role={role}
      aria-current={ariaCurrent}
    >
      {children}
    </a>
  );
}
