# -*- coding: utf-8 -*-
# vim: ft=jinja
{% from tpldir ~ "/map.jinja" import betterleaks with context %}
betterleaks-teardown-symlink:
  file.absent:
    - name: {{ betterleaks.bin_dir }}/betterleaks
betterleaks-teardown-install-dir:
  file.absent:
    - name: {{ betterleaks.install_dir }}
