import type { ReactNode } from "react";
import { Icon, type IconName } from "./Icon";

export function PageHeading({ title, text, children }: { title: string; text?: string; children?: ReactNode }) {
  return <header className="product-heading">
    <div><h1>{title}</h1>{text && <p>{text}</p>}</div>{children}
  </header>;
}

export function Empty({ icon, title, children }: { icon: IconName; title: string; children: ReactNode }) {
  return <div className="product-empty"><Icon name={icon} size={23} /><h3>{title}</h3>{children}</div>;
}
