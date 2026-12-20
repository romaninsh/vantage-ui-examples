import type { ReactNode } from "react";
import { useConnection } from "@vantage-ui/client/react";

export function ConnectionGate({ children }: { children?: ReactNode }) {
  const { status, error } = useConnection();
  if (status === "refused") return <p role="alert">Связь отклонена: {error}</p>;
  if (status === "protocol_mismatch") return <p role="alert">Страница устарела. Обновите её. ({error})</p>;
  return children ?? <p className="connecting">Устанавливаем связь с орбитой…</p>;
}
