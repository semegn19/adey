"use client";
import { useState } from "react";
import { useUiTranslation } from "@/context/LocaleContext";
import { Input, type InputProps } from "./input";
import { Icon } from "./icon";
export function PasswordInput(props: Omit<InputProps, "type" | "trailing">) {
  const [visible, setVisible] = useState(false);
  const tr = useUiTranslation();
  const ariaLabel = (visible ? tr("Hide {field}") : tr("Show {field}")).replace(
    "{field}",
    props.label.toLowerCase(),
  );
  return <Input {...props} type={visible ? "text" : "password"} trailing={<button className="password-toggle" type="button" disabled={props.disabled} aria-label={ariaLabel} aria-pressed={visible} aria-controls={props.id} onClick={() => setVisible(value => !value)}><Icon name={visible ? "eyeOff" : "eye"} /></button>} />;
}
