import { useState } from 'react';

const OPTIONS = [
  ['', 'Everyone'],
  ['at_risk', 'At warning or drop'],
  ['warning', 'At warning'],
  ['drop', 'At drop threshold'],
  ['ok', 'Below warning'],
];

// eslint-disable-next-line react-refresh/only-export-components
export function useStatusFilter() {
  return useState('');
}

/** Narrow a student table to where each student stands against the course's thresholds. */
export default function StatusFilter({ value, onChange }) {
  return (
    <select aria-label="Threshold status" value={value} onChange={(event) => onChange(event.target.value)}>
      {OPTIONS.map(([key, label]) => (
        <option key={key} value={key}>
          {label}
        </option>
      ))}
    </select>
  );
}
