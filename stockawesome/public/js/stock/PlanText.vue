<template><text :transform="`translate(${x} ${y}) scale(.01)`" :font-size="size * 100" dy=".35em"><slot /></text></template>
<script setup>
// browsers space letters badly in type smaller than a pixel, so write big and scale down
defineProps({ x: Number, y: Number, size: Number });
</script>
