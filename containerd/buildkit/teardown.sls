# -*- coding: utf-8 -*-
# vim: ft=jinja
{% from tpldir ~ "/map.jinja" import buildkit with context %}
buildkit-teardown-service:
  service.dead:
    - name: {{ buildkit.service }}
    - enable: false
    - onlyif: systemctl list-unit-files {{ buildkit.service }}.service | grep -q {{ buildkit.service }}.service
buildkit-teardown-unit:
  file.absent:
    - name: /etc/systemd/system/{{ buildkit.service }}.service
    - require:
      - service: buildkit-teardown-service
buildkit-teardown-buildctl-symlink:
  file.absent:
    - name: {{ buildkit.bin_dir }}/buildctl
buildkit-teardown-buildkitd-symlink:
  file.absent:
    - name: {{ buildkit.bin_dir }}/buildkitd
buildkit-teardown-install-dir:
  file.absent:
    - name: {{ buildkit.install_dir }}
buildkit-teardown-socket:
  file.absent:
    - name: /run/buildkit
    - require:
      - service: buildkit-teardown-service
buildkit-teardown-reset-failed:
  cmd.run:
    - name: systemctl reset-failed {{ buildkit.service }}.service
    - onlyif: systemctl is-failed --quiet {{ buildkit.service }}.service
    - require:
      - file: buildkit-teardown-unit
