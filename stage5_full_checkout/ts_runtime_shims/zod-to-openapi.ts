// Minimal offline shim for `@asteasolutions/zod-to-openapi` used by express-typescript's userModel.ts.
export function extendZodWithOpenApi(_z: unknown): void {
  // No-op for pure schema/domain type-checking & runtime execution.
}
