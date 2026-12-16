# -*- coding: utf-8 -*-
# vim: ft=jinja
{% from tpldir ~ "/map.jinja" import drawio with context %}
drawio-packages:
  pkg.removed:
    - name: draw.io
drawio-install-dir:
  file.absent:
    - name: {{ drawio.install_dir }}
