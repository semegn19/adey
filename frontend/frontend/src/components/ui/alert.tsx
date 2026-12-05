import type { ComponentProps } from "react";
import { Icon } from "./icon";
export function Alert({ children, className = "", ...props }: ComponentProps<"div">) {
  return <div {...props} role="alert" className={`alert ${className}`}><Icon name="alert" /><div>{children}</div></div>;
}
