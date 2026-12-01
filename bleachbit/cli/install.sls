# -*- coding: utf-8 -*-
# vim: ft=jinja
{% from tpldir ~ "/map.jinja" import bleachbit with context %}
{#- Detect distribution release -> release asset suffix (ubuntu2404, debian12, ...) #}
{% set os = grains['os']|lower %}
{% if os == 'ubuntu' %}
  {% set release = 'ubuntu' ~ grains['osrelease']|replace('.', '') %}
{% elif os == 'debian' %}
  {% set release = 'debian' ~ grains['osmajorrelease'] %}
{% else %}
  {% set release = os ~ grains['osrelease'] %}
{% endif %}
{% if release not in bleachbit.releases %}
bleachbit-unsupported-release:
  test.fail_without_changes:
    - name: "bleachbit .deb packages exist for {{ bleachbit.releases|join(', ') }} only (detected: {{ release }})"
{% else %}
{#- The packages are built with Debian revision 0 #}
{% set deb_version = bleachbit.version ~ '-0' %}
{% set release_url = bleachbit.base_url ~ '/v' ~ bleachbit.version %}
{% set asset = 'bleachbit_' ~ deb_version ~ '_all_' ~ release ~ '.deb' %}
{% set package_file = bleachbit.install_dir ~ '/' ~ bleachbit.version ~ '/' ~ asset %}
bleachbit-package-file:
  file.managed:
    - name: {{ package_file }}
    - source: {{ release_url }}/{{ asset }}
    - source_hash: {{ release_url }}/bleachbit-{{ bleachbit.version }}-sha256sum.txt
    - makedirs: true
    - user: root
    - group: root
    - mode: '0644'
bleachbit-packages:
  pkg.installed:
    - sources:
      - bleachbit: {{ package_file }}
    - require:
      - file: bleachbit-package-file
    {#- With a local `sources` path Salt reads the package file before deciding,
        so skip when the pinned version is already installed ("ii": a removed
        package whose config files remain still reports its version). #}
    - unless: dpkg-query -W -f='${db:Status-Abbrev}${Version}' bleachbit 2>/dev/null | grep -qxF 'ii {{ deb_version }}'
{% endif %}
