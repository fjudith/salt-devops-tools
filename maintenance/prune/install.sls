# -*- coding: utf-8 -*-
# vim: ft=jinja
{% from tpldir ~ "/map.jinja" import prune with context %}
{#- The script needs PyYAML; the package name differs by family. #}
{% set yaml_pkg = 'python3-pyyaml' if grains['os_family']|lower == 'redhat' else 'python3-yaml' %}
prune-versions-deps:
  pkg.installed:
    - name: {{ yaml_pkg }}
prune-versions-script:
  file.managed:
    - name: {{ prune.bin_path }}
    - source: salt://scripts/prune-versions.py
    - user: root
    - group: root
    - mode: '0755'
    - require:
      - pkg: prune-versions-deps
prune-versions-service-unit:
  file.managed:
    - name: /etc/systemd/system/prune-versions.service
    - source: salt://maintenance/prune/files/prune-versions.service
    - user: root
    - group: root
    - mode: '0644'
    - template: jinja
    - defaults:
        bin_path: {{ prune.bin_path }}
        keep: {{ prune.keep }}
        repo_dir: {{ prune.repo_dir }}
        pillar_dir: {{ prune.pillar_dir }}
    - require:
      - file: prune-versions-script
prune-versions-timer-unit:
  file.managed:
    - name: /etc/systemd/system/prune-versions.timer
    - source: salt://maintenance/prune/files/prune-versions.timer
    - user: root
    - group: root
    - mode: '0644'
    - template: jinja
    - defaults:
        on_calendar: {{ prune.on_calendar }}
        randomized_delay: {{ prune.randomized_delay }}
    - require:
      - file: prune-versions-service-unit
{#- Only the timer is enabled. The service runs the script, so highstate never prunes. #}
prune-versions-timer:
  service.running:
    - name: prune-versions.timer
    - enable: true
    - watch:
      - file: prune-versions-timer-unit
      - file: prune-versions-service-unit
