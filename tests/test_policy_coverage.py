"""Security policy coverage and first-match audit privacy regressions."""
import unittest
from pathlib import Path
import yaml
ROOT = Path(__file__).resolve().parents[1]

class CoverageTests(unittest.TestCase):
    def test_secret_operations_never_select_body_logging(self):
        policy=yaml.safe_load((ROOT/'terraform/kind/audit-policy.yaml').read_text())
        for resource in ('secrets','configmaps'):
            for verb in ('get','list','watch','create','update','patch','delete'):
                for rule in policy['rules']:
                    if rule.get('verbs') and verb not in rule['verbs']:continue
                    groups=rule.get('resources')
                    if groups and not any(g['group']=='' and resource in g['resources'] for g in groups):continue
                    self.assertEqual(rule['level'],'Metadata')
                    break
                else:self.fail('No audit rule matched')

    def test_gatekeeper_container_coverage(self):
        for path in (ROOT/'gatekeeper/constraint-templates').glob('*.yaml'):
            text=path.read_text()
            if 'input_containers[c]' not in text:continue
            self.assertIn('spec.initContainers[_]',text,path.name)
            if path.stem!='require-resources':self.assertIn('spec.ephemeralContainers[_]',text,path.name)
            else:self.assertNotIn('spec.ephemeralContainers[_]',text)

    def test_native_subresource_and_container_coverage(self):
        for path in (ROOT/'kustomize/base/vap').glob('0*.yaml'):
            policy=yaml.safe_load(path.read_text())['spec']
            self.assertIn('pods/ephemeralcontainers',policy['matchConstraints']['resourceRules'][0]['resources'])
            expressions=[v['expression'] for v in policy['validations']]
            if any('object.spec.containers' in e for e in expressions):
                self.assertTrue(any('object.spec.initContainers' in e for e in expressions),path.name)
                if 'require-resources' not in path.name:self.assertTrue(any('object.spec.ephemeralContainers' in e for e in expressions),path.name)
