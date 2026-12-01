# -*- coding: utf-8 -*-
# vim: ft=jinja
{% from tpldir ~ "/map.jinja" import bleachbit with context %}
bleachbit-packages:
  pkg.removed:
    - name: bleachbit
bleachbit-install-dir:
  file.absent:
    - name: {{ bleachbit.install_dir }}
