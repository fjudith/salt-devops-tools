# -*- coding: utf-8 -*-
# vim: ft=jinja
{% from tpldir ~ "/map.jinja" import zensical with context %}
zensical-teardown-binary:
  file.absent:
    - name: {{ zensical.bin_dir }}/zensical
zensical-teardown-tool-dir:
  file.absent:
    - name: {{ zensical.tool_dir | replace('/tools', '') if zensical.tool_dir.endswith('/tools') else zensical.tool_dir }}
