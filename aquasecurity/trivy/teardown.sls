# -*- coding: utf-8 -*-
# vim: ft=jinja
{% from tpldir ~ "/map.jinja" import trivy with context %}
trivy-packages:
  pkg.removed:
    - name: trivy
trivy-install-dir:
  file.absent:
    - name: {{ trivy.install_dir }}
