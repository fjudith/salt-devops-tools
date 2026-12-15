# -*- coding: utf-8 -*-
# vim: ft=jinja
{% from tpldir ~ "/map.jinja" import zensical with context %}
{#- Requires the Salt-managed uv (uv.cli). #}
{% set env = {
  'UV_TOOL_DIR': zensical.tool_dir,
  'UV_TOOL_BIN_DIR': zensical.bin_dir,
  'UV_PYTHON_INSTALL_DIR': zensical.tool_dir ~ '/python',
} %}
zensical-tool-dir:
  file.directory:
    - name: {{ zensical.tool_dir }}
    - user: root
    - group: root
    - mode: '0755'
    - makedirs: true
zensical-install:
  cmd.run:
    - name: {{ zensical.uv_bin }} tool install --force --python {{ zensical.python }} zensical=={{ zensical.version }}
    - env:
  {%- for k, v in env.items() %}
      - {{ k }}: {{ v }}
  {%- endfor %}
    - unless: test "$({{ zensical.bin_dir }}/zensical --version 2>/dev/null | grep -o '{{ zensical.version }}')" = "{{ zensical.version }}"
    - onlyif: test -x {{ zensical.uv_bin }}
    - require:
      - file: zensical-tool-dir
