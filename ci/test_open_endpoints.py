"""Exercise the source scanner with guarded and unguarded controllers."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location('scanner', Path(__file__).with_name('open-endpoints.py'))
scanner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(scanner)


class OpenEndpointsTest(unittest.TestCase):
    def scan(self, name, login='', guard=''):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'src/main/java/controller/metatable' / name
            path.parent.mkdir(parents=True)
            path.write_text('''@RestController
@RequestMapping("/admin/meta-table")
%s
public class Example {

    %s
    @PostMapping("/{tableCode}/data/create")
    public void create() {}
}
''' % (login, guard))
            return scanner.open_writes(directory)

    def test_reviewed_dynamic_guard_requires_exact_controller_and_admin_login(self):
        self.assertEqual(set(), self.scan('MetaTableController.java',
                         '@SaCheckLogin(type = StpAdminUtil.TYPE)',
                         '@MetaTablePermission(MetaTablePermission.Action.ADD)'))
        for name, login in [('AnotherController.java', '@SaCheckLogin(type = StpAdminUtil.TYPE)'),
                            ('MetaTableController.java', '')]:
            self.assertEqual({'POST /admin/meta-table/{tableCode}/data/create'},
                             self.scan(name, login, '@MetaTablePermission(MetaTablePermission.Action.ADD)'))

    def test_login_alone_and_missing_action_are_reported(self):
        self.assertEqual({'POST /admin/meta-table/{tableCode}/data/create'},
                         self.scan('MetaTableController.java', '@SaCheckLogin(type = StpAdminUtil.TYPE)'))

    def test_existing_static_permission_is_still_guarded(self):
        self.assertEqual(set(), self.scan('AnotherController.java', '', '@SaCheckPermission("example:add")'))


if __name__ == '__main__':
    unittest.main()
