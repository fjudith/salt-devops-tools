# -*- coding: utf-8 -*-
# vim: ft=jinja
{% from tpldir ~ "/map.jinja" import buildkit with context %}
include:
  {%- if buildkit.enabled %}
  - .install
  {%- else %}
  - .teardown
  {% endif %}
