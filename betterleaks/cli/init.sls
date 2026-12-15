# -*- coding: utf-8 -*-
# vim: ft=jinja
{% from tpldir ~ "/map.jinja" import betterleaks with context %}
include:
  {%- if betterleaks.enabled %}
  - .install
  {%- else %}
  - .teardown
  {%- endif %}
