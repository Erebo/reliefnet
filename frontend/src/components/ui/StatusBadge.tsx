import React from 'react';
import {
  AlertTriangle,
  Ban,
  CheckCircle2,
  Clock,
  Info,
  Truck,
} from 'lucide-react';
import { cn } from '../../lib/utils';

interface StatusBadgeProps {
  status: string;
  label?: string;
  className?: string;
  size?: 'sm' | 'md';
}

/**
 * Displays semantic operational state using color paired with an explicit icon
 * and text label so urgency and status never rely on color alone.
 */
export const StatusBadge: React.FC<StatusBadgeProps> = ({
  status,
  label,
  className,
  size = 'md',
}) => {
  const normalized = status.toUpperCase().replace(/\s+/g, '_');

  let colorClasses = 'bg-slate-100 text-slate-700 border-slate-200';
  let Icon = Info;

  if (['CRITICAL', 'CRITICAL_GAP', 'SEVERELY_FLOODED', 'AWAITING_RELIEF'].includes(normalized)) {
    colorClasses = 'bg-red-50 text-red-800 border-red-200';
    Icon = AlertTriangle;
  } else if (['REJECTED', 'CANCELLED'].includes(normalized)) {
    colorClasses = 'bg-red-50 text-red-800 border-red-200';
    Icon = Ban;
  } else if (['SEVERE', 'RESPONSE_GAP', 'PARTIALLY_FLOODED', 'HIGH', 'WARNING'].includes(normalized)) {
    colorClasses = 'bg-amber-50 text-amber-900 border-amber-200';
    Icon = AlertTriangle;
  } else if (['VERIFICATION_REQUIRED', 'UNVERIFIED', 'PENDING_VERIFICATION', 'PENDING', 'PARTIALLY_VERIFIED'].includes(normalized)) {
    colorClasses = 'bg-orange-50 text-orange-800 border-orange-200';
    Icon = Clock;
  } else if (['ASSIGNED', 'ACCEPTED', 'PREPARING', 'DISPATCHED', 'IN_TRANSIT', 'IN_PROGRESS', 'ACTIVE', 'RELIEF_DISPATCHED'].includes(normalized)) {
    colorClasses = 'bg-blue-50 text-blue-800 border-blue-200';
    Icon = Truck;
  } else if (['DELIVERED', 'VERIFIED', 'RESOLVED', 'SAFE', 'LOW', 'SUCCESS', 'AVAILABLE', 'VERIFIED_NEED'].includes(normalized)) {
    colorClasses = 'bg-emerald-50 text-emerald-800 border-emerald-200';
    Icon = CheckCircle2;
  } else if (['DEMO_DATA', 'SIMULATION', 'HISTORICAL'].includes(normalized)) {
    colorClasses = 'bg-amber-50 text-amber-900 border-amber-300 tabular-nums';
    Icon = Info;
  }

  const sizeClasses = size === 'sm' ? 'text-xs px-2 py-0.5' : 'text-xs px-2.5 py-1';

  return (
    <span
      className={cn(
        'inline-flex items-center gap-1.5 font-semibold rounded-md border whitespace-nowrap leading-none',
        sizeClasses,
        colorClasses,
        className
      )}
    >
      <Icon className="w-3.5 h-3.5 flex-shrink-0" aria-hidden="true" />
      <span>
        {label || (normalized === 'DEMO_DATA' ? 'Sample data' : status.replace(/_/g, ' '))}
      </span>
    </span>
  );
};
