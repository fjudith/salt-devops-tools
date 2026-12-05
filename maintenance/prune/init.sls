# -*- coding: utf-8 -*-
# vim: ft=jinja
{% from tpldir ~ "/map.jinja" import prune with context %}
include:
  {%- if prune.enabled %}
  - .install
  {%- else %}
  - .teardown
  {%- endif %}
