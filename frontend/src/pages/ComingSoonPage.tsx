import { Hammer } from "lucide-react";
import type { NavItem } from "../components/layout/navItems";
import { Card } from "../components/ui/Card";
import { EmptyState } from "../components/ui/States";

/** Honest placeholder for screens that a later build phase delivers. */
export default function ComingSoonPage({ item }: { item: NavItem }) {
  const Icon = item.icon;
  return (
    <div className="space-y-6">
      <div className="flex items-center gap-3">
        <Icon size={22} className="text-accent" />
        <h1 className="text-xl font-semibold">{item.label}</h1>
      </div>
      <Card>
        <EmptyState icon={Hammer} title={`This screen is built in Phase ${item.phase}`}>
          {item.description}
        </EmptyState>
      </Card>
    </div>
  );
}
