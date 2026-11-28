# -*- coding: utf-8 -*-
# vim: ft=jinja

{% from tpldir ~ "/map.jinja" import githubcli with context %}

githubcli-packages:
  pkg.removed:
    - name: gh

githubcli-install-dir:
  file.absent:
    - name: {{ githubcli.install_dir }}
