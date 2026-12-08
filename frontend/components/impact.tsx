"use client";

import { useState } from "react";
import { Calculator } from "lucide-react";
import { Panel } from "./shared";

const fields = {
  employees: { label: "Employees", value: 100 },
  dailyMinutes: { label: "Daily search time per employee (minutes)", value: 20 },
  days: { label: "Working days per year", value: 230 },
  labor: { label: "Average hourly labor cost (USD)", value: 60 },
  searchReduction: { label: "Search time reduction (%)", value: 30, max: 100 },
  auditHours: { label: "Annual audit preparation hours", value: 350 },
  auditReduction: { label: "Audit preparation reduction (%)", value: 25, max: 100 },
  reviewHours: { label: "Annual document review hours", value: 160 },
  reviewReduction: { label: "Document review reduction (%)", value: 20, max: 100 },
  implementation: { label: "Implementation investment (USD)", value: 25000 },
  operating: { label: "Monthly operating cost (USD)", value: 800 },
} as const;

type Field = keyof typeof fields;

const initialValues = Object.fromEntries(Object.entries(fields).map(([key, field]) => [key, field.value])) as Record<Field, number>;
const number = new Intl.NumberFormat("en-US", { maximumFractionDigits: 1 });
const dollars = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 0 });

export function BusinessImpact() {
  const [values, setValues] = useState(initialValues);
  const searchHours = values.employees * values.dailyMinutes / 60 * values.days;
  const searchRecovered = searchHours * values.searchReduction / 100;
  const auditRecovered = values.auditHours * values.auditReduction / 100;
  const reviewRecovered = values.reviewHours * values.reviewReduction / 100;
  const total = searchRecovered + auditRecovered + reviewRecovered;
  const economicBenefit = total * values.labor;
  const operatingCost = values.operating * 12;
  const net = economicBenefit - operatingCost;
  const payback = net > 0 ? values.implementation / net * 12 : null;
  return <div className="impact-grid">
    <Panel title="Scenario inputs" description="Enter mutually exclusive hours. Exclude audit preparation and document review from daily search time, and exclude document review from audit preparation.">
      <div className="form-grid in-panel">{(Object.keys(fields) as Field[]).map(key => {
        const field = fields[key];
        const max = "max" in field ? field.max : undefined;
        return <label key={key}>{field.label}<input type="number" min={0} max={max} step="any" value={values[key]}
          onChange={event => setValues({ ...values, [key]: Math.min(max ?? Number.MAX_SAFE_INTEGER, Math.max(0, Number(event.target.value))) })} /></label>;
      })}</div>
    </Panel>
    <Panel title="Illustrative annual impact" description="Hypothetical labor capacity model. Dollar amounts value the time recovered at the stated labor rate." action={<span className="feature-icon"><Calculator size={19} /></span>}>
      <div className="impact-highlight"><span>Estimated net annual benefit</span><strong>{dollars.format(net)}</strong></div>
      <div className="key-values">
        <div><span>Annual knowledge search</span><strong>{number.format(searchHours)} hr</strong></div>
        <div><span>Knowledge search recovered</span><strong>{number.format(searchRecovered)} hr</strong></div>
        <div><span>Audit preparation recovered</span><strong>{number.format(auditRecovered)} hr</strong></div>
        <div><span>Document reviews recovered</span><strong>{number.format(reviewRecovered)} hr</strong></div>
        <div><span>Total labor capacity recovered</span><strong>{number.format(total)} hr</strong></div>
        <div><span>Annual economic benefit</span><strong>{dollars.format(economicBenefit)}</strong></div>
        <div><span>Annual operating cost</span><strong>{dollars.format(operatingCost)}</strong></div>
        <div><span>Illustrative payback</span><strong>{payback == null ? "No positive net benefit" : `${number.format(payback)} months`}</strong></div>
      </div>
      <details className="trace-details"><summary>Formulas and assumptions</summary><ul>
        <li>Search hours = employees × minutes per day ÷ 60 × working days.</li>
        <li>Each recovered hour total = activity hours × estimated reduction percentage.</li>
        <li>Economic benefit = sum of recovered hours × hourly labor cost. Realized cash savings depend on staffing and spending decisions.</li>
        <li>Net benefit = economic benefit − 12 × monthly operating cost.</li>
        <li>Payback months = implementation investment ÷ positive net annual benefit × 12.</li>
      </ul></details>
    </Panel>
  </div>;
}
