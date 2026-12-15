# -*- coding: utf-8 -*-
# vim: ft=jinja
{% from tpldir ~ "/map.jinja" import zensical with context %}
include:
  {%- if zensical.enabled %}
  - .install
  {%- else %}
  - .teardown
  {%- endif %}
