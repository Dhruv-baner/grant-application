import type { FormState } from "./form";

/** One-click sample inputs for the walkthrough. Musterfeld is the brief's sample, the other is routine work. */
export const SAMPLES: { id: string; label: string; form: (year: number) => FormState }[] = [
  {
    id: "musterfeld",
    label: "Sample from the brief (R&D)",
    form: (year) => ({
      company_name: "Musterfeld Sensorik GmbH",
      company_description: "Makes vibration sensors for industrial pumps. Based in Augsburg.",
      employees: "85", annual_revenue: "14000000", registered_in_germany: "yes",
      project_title: "Battery-powered early-warning sensor for pump bearing damage",
      problem: "Warn of bearing damage in an industrial pump weeks before it fails, using a vibration sensor that runs on a small battery-powered chip.",
      uncertainty: "Nobody knows yet whether the early signal of damage can be told apart from normal pump noise with so little computing power on the chip.",
      novelty: "An early-warning sensor for pump bearings that works within the limited computing power of a small battery-powered chip. This is not known to be possible today.",
      approach: "Three signal-processing methods are being tested on a test rig. A university lab runs part of the signal-processing research.",
      project_start_year: "2025", team_headcount: "4", time_share_percent: "60",
      years: [{ year: String(year), personnel: "280000", contractors: "50000", depreciation: "20000" }],
    }),
  },
  {
    id: "website",
    label: "Website redesign (routine work)",
    form: (year) => ({
      company_name: "Beispiel Werbetechnik GmbH",
      company_description: "Signs and print advertising for local businesses.",
      employees: "12", annual_revenue: "1800000", registered_in_germany: "yes",
      project_title: "Company website redesign",
      problem: "Our website looks outdated and loads slowly. We want a redesign with a better mobile layout and a new logo.",
      uncertainty: "We know how to do this. There is no technical risk.",
      novelty: "Nothing new technically. It will look more modern.",
      approach: "We hire an agency, use a standard WordPress template and migrate our existing content.",
      project_start_year: String(year), team_headcount: "2", time_share_percent: "20",
      years: [{ year: String(year), personnel: "9000", contractors: "15000", depreciation: "0" }],
    }),
  },
];
