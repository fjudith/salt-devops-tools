# -*- coding: utf-8 -*-
# vim: ft=jinja
{% from tpldir ~ "/map.jinja" import drawio with context %}
{#- Detect architecture -> release asset suffix #}
{% set arch = salt['grains.get']('cpuarch') %}
{% if arch in ('x86_64', 'amd64') %}
  {% set deb_arch = 'amd64' %}
{% elif arch in ('aarch64', 'arm64') %}
  {% set deb_arch = 'arm64' %}
{% endif %}
{% if grains['os_family'] != 'Debian' %}
drawio-unsupported-os:
  test.fail_without_changes:
    - name: "drawio is installed from the .deb release, Debian family only (detected: {{ grains['os_family'] }})"
{% elif deb_arch is not defined %}
drawio-unsupported-architecture:
  test.fail_without_changes:
    - name: "drawio supports x86_64 and aarch64 only (detected: {{ arch }})"
{% else %}
{% set release_url = drawio.base_url ~ '/v' ~ drawio.version %}
{% set asset = 'drawio-' ~ deb_arch ~ '-' ~ drawio.version ~ '.deb' %}
{% set package_file = drawio.install_dir ~ '/' ~ drawio.version ~ '/' ~ asset %}
drawio-package-file:
  file.managed:
    - name: {{ package_file }}
    - source: {{ release_url }}/{{ asset }}
    - source_hash: {{ release_url }}/Files-SHA256-Hashes.txt
    - makedirs: true
    - user: root
    - group: root
    - mode: '0644'
{#- The package is named draw.io; its postinst links /usr/bin/drawio. #}
drawio-packages:
  pkg.installed:
    - sources:
      - draw.io: {{ package_file }}
    - require:
      - file: drawio-package-file
    - unless: dpkg-query -W -f='${db:Status-Abbrev}${Version}' draw.io 2>/dev/null | grep -qxF 'ii {{ drawio.version }}'
{% endif %}
