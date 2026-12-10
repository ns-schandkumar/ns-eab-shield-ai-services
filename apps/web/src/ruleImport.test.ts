import { describe, expect, it } from 'vitest';

import { parseImportLines } from './ruleImport';

describe('parseImportLines', () => {
  it('parses rules and ignores blank lines and comments', () => {
    const rules = parseImportLines(
      '! Shield rules\n||ads.example^\n\nnews.example##.ad-slot',
      'core-ads',
      'ads',
    );

    expect(rules).toHaveLength(2);
    expect(rules[0].rule_key).toBe('core-ads:import-1');
    expect(rules[1].value).toBe('news.example##.ad-slot');
  });

  it('adds original-rule provenance and category', () => {
    const [rule] = parseImportLines('||ads.example^', 'core-ads', 'ads');

    expect(rule.category).toBe('ads');
    expect(rule.provenance).toEqual({
      source: 'admin-webui',
      license: 'Netskope-original',
    });
  });

  it('returns an empty batch for comments only', () => {
    expect(parseImportLines('! comment\n\n', 'core-ads', 'ads')).toEqual([]);
  });
});
