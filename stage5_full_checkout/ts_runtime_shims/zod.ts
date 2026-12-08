// Offline self-contained runtime + strict-TS shim for `zod` matching express-typescript's UserSchema usage.
// Supports z.object, z.string, z.number, z.date, z.enum, .email(), .int(), .min(), .max(), .optional(), .default(), z.infer<T>.

export interface ZodType<T = any> {
  readonly _output: T;
  parse(val: unknown): T;
  safeParse(val: unknown): { success: true; data: T } | { success: false; error: Error };
  optional(): ZodType<T | undefined>;
  nullable(): ZodType<T | null>;
  default(v: T): ZodType<T>;
  refine(fn: (v: T) => boolean, msg?: string): ZodType<T>;
  transform<U>(fn: (v: T) => U): ZodType<U>;
}

export type infer<T extends ZodType<any>> = T["_output"];

function makeType<T>(check: (v: unknown) => T): ZodType<T> {
  const obj: ZodType<T> = {
    _output: undefined as unknown as T,
    parse(val: unknown): T {
      return check(val);
    },
    safeParse(val: unknown) {
      try {
        return { success: true, data: check(val) };
      } catch (e) {
        return { success: false, error: e as Error };
      }
    },
    optional(): ZodType<T | undefined> {
      return makeType<T | undefined>((v) => (v === undefined ? undefined : check(v)));
    },
    nullable(): ZodType<T | null> {
      return makeType<T | null>((v) => (v === null ? null : check(v)));
    },
    default(defVal: T): ZodType<T> {
      return makeType<T>((v) => (v === undefined ? defVal : check(v)));
    },
    refine(fn: (v: T) => boolean, msg = "Refinement failed"): ZodType<T> {
      return makeType<T>((v) => {
        const res = check(v);
        if (!fn(res)) throw new Error(msg);
        return res;
      });
    },
    transform<U>(fn: (v: T) => U): ZodType<U> {
      return makeType<U>((v) => fn(check(v)));
    },
  };
  return obj;
}

export interface ZodString extends ZodType<string> {
  email(): ZodString;
  min(n: number): ZodString;
  max(n: number): ZodString;
  trim(): ZodString;
}

export interface ZodNumber extends ZodType<number> {
  int(): ZodNumber;
  min(n: number): ZodNumber;
  max(n: number): ZodNumber;
  positive(): ZodNumber;
}

function makeString(checks: Array<(s: string) => void> = []): ZodString {
  const base = makeType<string>((v) => {
    if (typeof v !== "string") throw new Error(`Expected string, got ${typeof v}`);
    for (const c of checks) c(v);
    return v;
  });
  return {
    ...base,
    email: () => makeString([...checks, (s) => { if (!s.includes("@")) throw new Error("Invalid email"); }]),
    min: (n: number) => makeString([...checks, (s) => { if (s.length < n) throw new Error("String too short"); }]),
    max: (n: number) => makeString([...checks, (s) => { if (s.length > n) throw new Error("String too long"); }]),
    trim: () => makeString(checks),
  };
}

function makeNumber(checks: Array<(n: number) => void> = []): ZodNumber {
  const base = makeType<number>((v) => {
    if (typeof v !== "number" || Number.isNaN(v)) throw new Error(`Expected number, got ${typeof v}`);
    for (const c of checks) c(v);
    return v;
  });
  return {
    ...base,
    int: () => makeNumber([...checks, (n) => { if (!Number.isInteger(n)) throw new Error("Expected integer"); }]),
    min: (lo: number) => makeNumber([...checks, (n) => { if (n < lo) throw new Error("Below min"); }]),
    max: (hi: number) => makeNumber([...checks, (n) => { if (n > hi) throw new Error("Above max"); }]),
    positive: () => makeNumber([...checks, (n) => { if (n <= 0) throw new Error("Expected positive"); }]),
  };
}

type ShapeOutput<S extends Record<string, ZodType<any>>> = {
  [K in keyof S as undefined extends S[K]["_output"] ? never : K]: S[K]["_output"];
} & {
  [K in keyof S as undefined extends S[K]["_output"] ? K : never]?: S[K]["_output"];
};

export interface ZodEnum<T extends readonly [string, ...string[]]> extends ZodType<T[number]> {
  readonly options: T;
  readonly enum: { [K in T[number]]: K };
}

export interface ZodObject<S extends Record<string, ZodType<any>>> extends ZodType<ShapeOutput<S>> {
  readonly shape: S;
}

export namespace z {
  export type infer<T extends ZodType<any>> = T["_output"];
}

export const z = {
  string: (): ZodString => makeString(),
  number: (): ZodNumber => makeNumber(),
  boolean: (): ZodType<boolean> => makeType<boolean>((v) => {
    if (typeof v !== "boolean") throw new Error("Expected boolean");
    return v;
  }),
  date: (): ZodType<Date> => makeType<Date>((v) => {
    if (!(v instanceof Date)) throw new Error("Expected Date");
    return v;
  }),
  enum: <U extends string, T extends readonly [U, ...U[]]>(values: T): ZodEnum<T> => {
    const base = makeType<T[number]>((v) => {
      if (typeof v !== "string" || !(values as readonly string[]).includes(v)) {
        throw new Error(`Invalid enum value: ${String(v)}`);
      }
      return v as T[number];
    });
    const enumMap = Object.fromEntries(values.map((v) => [v, v])) as unknown as { [K in T[number]]: K };
    return { ...base, options: values, enum: enumMap };
  },
  object: <S extends Record<string, ZodType<any>>>(shape: S): ZodObject<S> => {
    const base = makeType<ShapeOutput<S>>((v) => {
      if (typeof v !== "object" || v === null) throw new Error("Expected object");
      const inp = v as Record<string, unknown>;
      const out: Record<string, unknown> = {};
      for (const k of Object.keys(shape)) {
        const parsed = shape[k].parse(inp[k]);
        if (parsed !== undefined) out[k] = parsed;
      }
      return out as ShapeOutput<S>;
    });
    return { ...base, shape };
  },
};

export default z;
