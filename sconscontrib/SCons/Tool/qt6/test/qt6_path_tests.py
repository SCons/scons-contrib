# SPDX-License-Identifier: MIT
#
# Copyright The SCons Foundation

import os
import unittest
from unittest.mock import Mock, patch

import SCons.Environment
import SCons.Errors

import site_scons.site_tools.qt6 as qt6
from site_scons.site_tools.qt6.test import qtenv


QT_PATHS = {
    'QT_VERSION': '6.11.2',
    'QT_INSTALL_PREFIX': '/qt',
    'QT_HOST_LIBEXECS': '/qt-host/libexec',
    'QT_HOST_BINS': '/qt-host/bin',
    'QT_INSTALL_HEADERS': '/qt-target/include/qt6',
    'QT_INSTALL_LIBS': '/qt-target/lib64',
}


def _query_output(paths=None):
    paths = QT_PATHS if paths is None else paths
    return ''.join('%s:%s\n' % item for item in paths.items())


class _DiscoveryEnvironment(dict):
    def __init__(self, tools=None, **values):
        super().__init__(values)
        self.tools = tools or {}

    def WhereIs(self, command):
        return self.tools.get(command)


class Qt6PathTests(unittest.TestCase):
    def test_detects_split_fedora_paths_from_qtpaths6(self):
        env = _DiscoveryEnvironment(tools={'qtpaths6': '/bin/qtpaths6'})

        with patch.object(qt6.subprocess, 'check_output',
                          return_value=_query_output()):
            prefix, paths = qt6._detect_qt6(env)

        self.assertEqual(prefix, '/qt')
        self.assertEqual(paths, QT_PATHS)

    def test_falls_back_to_qmake6_when_qtpaths6_fails(self):
        env = _DiscoveryEnvironment(
            tools={'qtpaths6': '/bin/qtpaths6', 'qmake6': '/bin/qmake6'}
        )

        with patch.object(
                qt6.subprocess, 'check_output',
                side_effect=[OSError('qtpaths unavailable'), _query_output()]
        ) as query:
            prefix, paths = qt6._detect_qt6(env)

        self.assertEqual(prefix, '/qt')
        self.assertEqual(paths, QT_PATHS)
        self.assertEqual(
            query.call_args_list[0].args[0], ['/bin/qtpaths6', '--query']
        )
        self.assertEqual(
            query.call_args_list[1].args[0], ['/bin/qmake6', '-query']
        )

    def test_uses_qmake6_when_qtpaths6_is_not_installed(self):
        env = _DiscoveryEnvironment(tools={'qmake6': '/bin/qmake6'})

        with patch.object(qt6.subprocess, 'check_output',
                          return_value=_query_output()) as query:
            prefix, paths = qt6._detect_qt6(env)

        self.assertEqual(prefix, '/qt')
        self.assertEqual(paths, QT_PATHS)
        query.assert_called_once_with(
            ['/bin/qmake6', '-query'], stderr=qt6.subprocess.STDOUT,
            universal_newlines=True,
        )

    def test_invalid_queries_are_ignored(self):
        invalid_outputs = [
            '',
            _query_output(dict(QT_PATHS, QT_VERSION='5.15.2')),
            _query_output(dict(QT_PATHS, QT_INSTALL_HEADERS='')),
            _query_output(dict(QT_PATHS, QT_HOST_LIBEXECS='')),
            _query_output(dict(QT_PATHS, QT_INSTALL_LIBS='relative/lib')),
        ]
        for output in invalid_outputs:
            with self.subTest(output=output):
                env = _DiscoveryEnvironment(tools={'qtpaths6': '/bin/qtpaths6'})
                with patch.dict(os.environ, {'QTDIR': ''}):
                    with patch.object(qt6.subprocess, 'check_output',
                                      return_value=output):
                        with self.assertRaises(qt6.SCons.Errors.StopError):
                            qt6._detect_qt6(env)

    def test_explicit_construction_directory_precedes_queries(self):
        env = _DiscoveryEnvironment(QT6DIR='/explicit/qt')

        with patch.object(qt6.subprocess, 'check_output') as query:
            prefix, paths = qt6._detect_qt6(env)

        self.assertEqual(prefix, '/explicit/qt')
        self.assertIsNone(paths)
        query.assert_not_called()

    def test_construction_qtdir_precedes_shell_qt6dir(self):
        env = _DiscoveryEnvironment(QTDIR='/construction/qt')

        with patch.dict(os.environ, {'QT6DIR': '/shell/qt'}):
            prefix, paths = qt6._detect_qt6(env)

        self.assertEqual(prefix, '/construction/qt')
        self.assertIsNone(paths)

    def test_shell_qt6dir_precedes_queries(self):
        env = _DiscoveryEnvironment()

        with patch.dict(os.environ, {'QT6DIR': '/shell/qt'}):
            with patch.object(qt6.subprocess, 'check_output') as query:
                prefix, paths = qt6._detect_qt6(env)

        self.assertEqual(prefix, '/shell/qt')
        self.assertIsNone(paths)
        query.assert_not_called()

    def test_qtdir_from_shell_is_only_used_after_queries(self):
        env = _DiscoveryEnvironment(tools={'qtpaths6': '/bin/qtpaths6'})

        with patch.dict(os.environ, {'QTDIR': '/legacy/qt'}):
            with patch.object(qt6.subprocess, 'check_output',
                              return_value=_query_output()):
                prefix, paths = qt6._detect_qt6(env)

        self.assertEqual(prefix, '/qt')
        self.assertEqual(paths, QT_PATHS)

    def test_qtdir_from_shell_is_fallback_without_qt_queries(self):
        env = _DiscoveryEnvironment()

        with patch.dict(os.environ, {'QTDIR': '/legacy/qt'}):
            prefix, paths = qt6._detect_qt6(env)

        self.assertEqual(prefix, '/legacy/qt')
        self.assertIsNone(paths)

    def test_generate_uses_host_tools_and_target_module_paths(self):
        env = SCons.Environment.Environment(tools=['default'])
        env['ENV']['PATH'] = ''
        env.WhereIs = Mock(side_effect=lambda command: {
            'qtpaths6': '/bin/qtpaths6',
        }.get(command))
        env.Detect = Mock(return_value=None)

        def executable(path, mode):
            return path in {
                '/qt-host/libexec/moc',
                '/qt-host/libexec/uic',
                '/qt-host/libexec/rcc',
            }

        with patch.object(qt6.subprocess, 'check_output',
                          return_value=_query_output()), \
                patch.object(qt6.os, 'access', side_effect=executable):
            qt6.generate(env)
            env.EnableQt6Modules(['QtCore'])

        self.assertEqual(env['QT6_MOC'], '/qt-host/libexec/moc')
        self.assertEqual(env['QT6_UIC'], '/qt-host/libexec/uic')
        self.assertEqual(env['QT6_RCC'], '/qt-host/libexec/rcc')
        self.assertEqual(env['QT6DIR'], '/qt')
        self.assertEqual(env['QT6_INSTALL_HEADERS'], '/qt-target/include/qt6')
        self.assertEqual(env['QT6_INSTALL_LIBS'], '/qt-target/lib64')
        self.assertIn('$QT6_INSTALL_HEADERS', env['CPPPATH'])
        self.assertIn('$QT6_INSTALL_HEADERS/QtCore', env['CPPPATH'])
        self.assertIn('$QT6_INSTALL_LIBS', env['LIBPATH'])
        self.assertEqual(env['QT6_LUPDATE'], '')
        self.assertEqual(env['QT6_LRELEASE'], '')

    def test_generate_uses_legacy_subdirectories_for_explicit_prefix(self):
        env = SCons.Environment.Environment(
            tools=['default'], QT6DIR='/explicit/qt'
        )
        env.WhereIs = Mock(return_value=None)
        env.Detect = Mock(return_value=None)
        executable_paths = {
            '/explicit/qt/bin/moc',
            '/explicit/qt/bin/uic',
            '/explicit/qt/bin/rcc',
        }

        with patch.object(qt6.subprocess, 'check_output') as query, \
                patch.object(
                    qt6.os, 'access',
                    side_effect=lambda path, mode: path in executable_paths,
                ):
            qt6.generate(env)

        query.assert_not_called()
        self.assertEqual(env['QT6_MOC'], '/explicit/qt/bin/moc')
        self.assertEqual(env['QT6_HOST_LIBEXECS'], '$QT6DIR/libexec')
        self.assertEqual(env['QT6_HOST_BINS'], '$QT6DIR/bin')
        self.assertEqual(env.subst('$QT6_INSTALL_HEADERS'), '/explicit/qt/include')
        self.assertEqual(env.subst('$QT6_INSTALL_LIBS'), '/explicit/qt/lib')

    def test_cross_compile_transforms_target_headers_for_moc(self):
        env = SCons.Environment.Environment(
            tools=['default'], QT6DIR='/target/qt'
        )
        env.WhereIs = Mock(return_value=None)
        env.Detect = Mock(return_value=None)
        executable_paths = {
            '/target/qt/bin/moc',
            '/target/qt/bin/uic',
            '/target/qt/bin/rcc',
        }

        with patch.object(
                qt6.os, 'access',
                side_effect=lambda path, mode: path in executable_paths,
        ), patch.object(
                qt6, 'transformToWinePath',
                side_effect=lambda path: 'wine:' + path,
        ) as transform_path:
            qt6.generate(env)
            env.EnableQt6Modules(['QtCore'], crosscompiling=True)

        self.assertIn('wine:/target/qt/include', env['QT6_MOCCPPPATH'])
        self.assertIn(
            'wine:/target/qt/include/QtCore', env['QT6_MOCCPPPATH']
        )
        self.assertEqual(transform_path.call_args_list[0].args[0], '/target/qt')
        self.assertEqual(
            transform_path.call_args_list[1].args[0], '/target/qt/include'
        )

    def test_test_environment_does_not_set_empty_qt6dir(self):
        class FakeEnvironment:
            def __init__(self):
                self.values = {'ENV': {}}

            def __getitem__(self, key):
                return self.values[key]

            def __setitem__(self, key, value):
                self.values[key] = value

            def get(self, key, default=None):
                return self.values.get(key, default)

            def subst(self, value):
                return value

            def Tool(self, *args, **kwargs):
                pass

            def Append(self, **kwargs):
                pass

        env = FakeEnvironment()
        with patch.object(qtenv, 'detectLatestQtVersion', return_value=''):
            qtenv.createQtEnvironment(env=env)

        self.assertNotIn('QT6DIR', env.values)


if __name__ == '__main__':
    unittest.main()
