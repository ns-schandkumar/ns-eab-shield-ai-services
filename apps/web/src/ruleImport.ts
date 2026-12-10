export interface FilterImport {
  rule_key: string;
  value: string;
  category: string;
  provenance: {
    source: string;
    license: string;
  };
}

export function parseImportLines(
  text: string,
  catalogueSlug: string,
  category: string,
): FilterImport[] {
  return text
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter((line) => line.length > 0 && !line.startsWith('!'))
    .map((value, index) => ({
      rule_key: `${catalogueSlug}:import-${index + 1}`,
      value,
      category,
      provenance: {
        source: 'admin-webui',
        license: 'Netskope-original',
      },
    }));
}
