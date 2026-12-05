# -*- coding: utf-8 -*-
# vim: ft=jinja
{% from tpldir ~ "/map.jinja" import prune with context %}
prune-versions-timer-dead:
  service.dead:
    - name: prune-versions.timer
    - enable: false
    - onlyif: test -f /etc/systemd/system/prune-versions.timer
prune-versions-timer-unit-absent:
  file.absent:
    - name: /etc/systemd/system/prune-versions.timer
    - require:
      - service: prune-versions-timer-dead
prune-versions-service-unit-absent:
  file.absent:
    - name: /etc/systemd/system/prune-versions.service
    - require:
      - service: prune-versions-timer-dead
prune-versions-script-absent:
  file.absent:
    - name: {{ prune.bin_path }}
